package com.inpersonmeetkit.app;

import java.io.IOException;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.inpersonmeetkit.app.SpeakerTimelinePolicyTest.*;

/** Actual production-mode selection + reviewed core, synthetic temp-file store;
 * never opens Android DB, no real authority, no normal caller. */
public final class ProductionSpeakerReviewBindingTest {
    static final class Verified implements SpeakerReviewSelection.ProductionBinding {
        final SpeakerTimelineSidecar.Timeline timeline;final SpeakerReviewSelection.Scope scope;
        final PrivateSpeakerAliasCoreTest.Disk disk;boolean absent,denied,throwClose;volatile boolean current=true;int opens,leases,closes;
        Verified(SpeakerTimelineSidecar.Timeline t,long g,PrivateSpeakerAliasCoreTest.Disk d){timeline=t;scope=PrivateSpeakerAliasCoreTest.scope(t,g);disk=d;}
        public boolean current(SpeakerReviewSelection.Scope s){return current&&s==scope;}
        public SpeakerTimelineSidecar.Timeline openExisting(SpeakerReviewSelection.Scope s)throws Exception{if(!current(s))throw new IOException();opens++;return timeline;}
        public SpeakerReviewSelection.AliasLease openVerifiedAliasLease(SpeakerReviewSelection.Scope s,SpeakerTimelineSidecar.Timeline t)throws Exception{
            if(!current(s)||t!=timeline)throw new IOException();leases++;
            if(absent)return null;
            return new SpeakerReviewSelection.AliasLease(){
                public PrivateSpeakerAliasCore.Authority authority(){return (scope,proof)->{if(denied||!current(scope)||proof!=timeline)throw new IOException("alias_held");};}
                public PrivateSpeakerAliasCore.Store store(){return disk;}
                public void close(){closes++;if(throwClose)throw new IllegalStateException("close held");}
            };
        }
    }
    static SpeakerAliasModel.Key find(SpeakerReviewSelection.Page p,String segment,int speaker){return PrivateSpeakerAliasCoreTest.find(p.rows,segment,speaker);}
    static String name(SpeakerReviewSelection.Page p,String segment,int speaker){return PrivateSpeakerAliasCoreTest.name(p.rows,segment,speaker);}
    public static void main(String[] args)throws Exception{
        Path dir=Files.createTempDirectory("production-speaker-binding-synthetic");
        try{
            SpeakerTimelineSidecar.Timeline t=PrivateSpeakerAliasCoreTest.timeline(PrivateSpeakerAliasCoreTest.E,hash('b'));
            PrivateSpeakerAliasCoreTest.Disk disk=new PrivateSpeakerAliasCoreTest.Disk(dir);
            SpeakerReviewSelection missing=SpeakerReviewSelection.production(PrivateSpeakerAliasCoreTest.scope(t,1),null);
            yes(!missing.available());denied(()->missing.open(true));
            Verified genericHost=new Verified(t,2,disk);
            SpeakerReviewSelection.Binding generic=new SpeakerReviewSelection.Binding(){
                public boolean current(SpeakerReviewSelection.Scope s){return genericHost.current(s);}
                public SpeakerTimelineSidecar.Timeline openExisting(SpeakerReviewSelection.Scope s)throws Exception{return genericHost.openExisting(s);}
            };
            SpeakerReviewSelection anonymous=SpeakerReviewSelection.production(genericHost.scope,generic);
            SpeakerReviewSelection.Page p=anonymous.open(true);yes(!p.rows.isEmpty()&&p.editable.isEmpty()&&genericHost.leases==0&&disk.writes==0);
            SpeakerAliasModel.Key anonymousKey=find(p,C,0);denied(()->anonymous.assign(anonymousKey,"no authority",true,0));yes(disk.writes==0);anonymous.close();
            Verified noLease=new Verified(t,3,disk);noLease.absent=true;
            SpeakerReviewSelection readOnly=SpeakerReviewSelection.production(noLease.scope,noLease);
            p=readOnly.open(true);yes(p.editable.isEmpty()&&noLease.leases==1&&disk.writes==0);readOnly.close();yes(noLease.closes==0);
            Verified deniedLease=new Verified(t,4,disk);deniedLease.denied=true;
            SpeakerReviewSelection blocked=SpeakerReviewSelection.production(deniedLease.scope,deniedLease);
            denied(()->blocked.open(true));yes(!blocked.available()&&deniedLease.closes==1&&disk.writes==0);
            Verified first=new Verified(t,5,disk);SpeakerReviewSelection selection=SpeakerReviewSelection.production(first.scope,first);
            p=selection.open(true);SpeakerAliasModel.Key k=find(p,C,0),sampleOnly=find(p,C,2);
            yes(p.editable.contains(k)&&!p.editable.contains(sampleOnly)&&p.editable.contains(find(p,D,0)));
            p=selection.assign(k,"Fictional example",true,0);yes(name(p,C,0).equals("Fictional example")&&name(p,D,0)==null&&disk.writes==1);
            selection.retire();selection.close();yes(first.closes==1);
            Verified next=new Verified(t,6,disk);SpeakerReviewSelection reopened=SpeakerReviewSelection.production(next.scope,next);p=reopened.open(true);
            yes(name(p,C,0).equals("Fictional example")&&p.editable.contains(find(p,C,0))&&disk.writes==1);
            denied(()->reopened.assign(k,"stale",true,0));yes(next.closes==1&&disk.writes==1);
            Verified erase=new Verified(t,7,disk);SpeakerReviewSelection remove=SpeakerReviewSelection.production(erase.scope,erase);p=remove.open(true);
            p=remove.assign(find(p,C,0),null,true,0);yes(name(p,C,0)==null&&disk.writes==2);remove.close();yes(erase.closes==1);
            Verified restore=new Verified(t,8,disk);SpeakerReviewSelection empty=SpeakerReviewSelection.production(restore.scope,restore);
            p=empty.open(true);yes(name(p,C,0)==null&&disk.writes==2);empty.close();
            Verified during=new Verified(t,9,disk);SpeakerReviewSelection pending=SpeakerReviewSelection.production(during.scope,during);
            p=pending.open(true);SpeakerAliasModel.Key target=find(p,C,0);
            disk.entered=new CountDownLatch(1);disk.release=new CountDownLatch(1);AtomicBoolean held=new AtomicBoolean();
            Thread worker=new Thread(()->{try{pending.assign(target,"no stale save",true,0);}catch(Exception e){held.set(true);}});
            worker.start();yes(disk.entered.await(3,TimeUnit.SECONDS));pending.retire();disk.release.countDown();worker.join(4000);
            yes(!worker.isAlive()&&held.get()&&disk.writes==2&&during.closes==1);pending.close();yes(during.closes==1);
            disk.entered=null;disk.release=null;
            Verified heldClose=new Verified(t,10,disk);heldClose.throwClose=true;
            SpeakerReviewSelection cleanup=SpeakerReviewSelection.production(heldClose.scope,heldClose);cleanup.open(true);
            denied(cleanup::close);denied(cleanup::close);yes(heldClose.closes==1&&!cleanup.available());
            System.out.println("PRODUCTION_SPEAKER_REVIEW_BINDING PASS "+checks);
        }finally{try(DirectoryStream<Path> files=Files.newDirectoryStream(dir)){for(Path p:files)Files.deleteIfExists(p);}Files.deleteIfExists(dir);}
    }
}
