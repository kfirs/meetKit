package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicLong;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotSqliteCoreTest.*;

/** Actual SQLite epoch and gesture policy with synthetic package pins. No
 * actual Android package, credentials, owner files, signer or activation. */
public final class ProductHebrewTrustIssuanceTest {
    public static void main(String[] args)throws Exception{
        ProductHebrewTrustIssuance.Pins pins=new ProductHebrewTrustIssuance.Pins("com.inpersonmeetkit.app",digest('b'),digest('a'),digest('c'));
        pins.verify(pins.packageName,Collections.singletonList(pins.signerSha),pins.artifactSha);yes(true);
        deny(()->pins.verify("com.other.app",Collections.singletonList(pins.signerSha),pins.artifactSha));
        deny(()->pins.verify(pins.packageName,Collections.singletonList(digest('d')),pins.artifactSha));
        deny(()->pins.verify(pins.packageName,Arrays.asList(pins.signerSha,digest('d')),pins.artifactSha));
        deny(()->pins.verify(pins.packageName,Collections.emptyList(),pins.artifactSha));
        deny(()->pins.verify(pins.packageName,Collections.singletonList(pins.signerSha),digest('d')));
        deny(()->new ProductHebrewTrustIssuance.Pins("com.inpersonmeetkit.app.journeytest",digest('b'),digest('a'),digest('c')));
        deny(()->ProductHebrewTrustIssuance.newLocalOwner(pins,new ProductHebrewTrustIssuance.Tap(0),5001));
        deny(()->ProductHebrewTrustIssuance.newLocalOwner(pins,new ProductHebrewTrustIssuance.Tap(10),0));
        ProductHebrewTrustIssuance.Tap consent=new ProductHebrewTrustIssuance.Tap(100);
        ProductHebrewTrustIssuance.LocalOwner owner=ProductHebrewTrustIssuance.newLocalOwner(pins,consent,102);Identity first=owner.identity(1);
        deny(()->ProductHebrewTrustIssuance.newLocalOwner(pins,consent,103));
        yes(first.same(ProductHebrewTrustIssuance.LocalOwner.decode(owner.encode(),pins).identity(1)));
        byte[] invalid=Arrays.copyOf(owner.encode(),owner.encode().length+1);deny(()->ProductHebrewTrustIssuance.LocalOwner.decode(invalid,pins));
        ProductHebrewTrustIssuance.Pins wrongPins=new ProductHebrewTrustIssuance.Pins(pins.packageName,digest('d'),pins.artifactSha,pins.distributionSha);
        deny(()->ProductHebrewTrustIssuance.LocalOwner.decode(owner.encode(),wrongPins));
        AtomicLong now=new AtomicLong(1000);ProductHebrewTrustIssuance.Gestures firstBook=new ProductHebrewTrustIssuance.Gestures(first,now::get);
        Gesture setup=firstBook.localTap(Action.ENABLE_LOCAL,null,0);yes(firstBook.authentic(setup,first));
        deny(()->firstBook.localTap(Action.NORMAL_CAPTURE_START,MID,1));deny(()->firstBook.localTap(Action.ENABLE_LOCAL,MID,1));
        Gesture foreign=new Gesture(Source.AGENT,Action.ENABLE_LOCAL,setup.nonce,null);yes(!firstBook.authentic(foreign,first));
        LegacyStartGesture original=new LegacyStartGesture(MID,"start",UUID.randomUUID().toString(),990);
        yes(original.dispatch(MID,"start",original.generation,1000));yes(firstBook.normalCapture(original));
        Gesture capture=new Gesture(Source.LOCAL_OWNER_UI,Action.NORMAL_CAPTURE_START,original.generation,MID);
        yes(firstBook.authentic(capture,first)&&!firstBook.authentic(new Gesture(Source.LOCAL_OWNER_UI,Action.NORMAL_CAPTURE_START,capture.nonce,SECOND),first));
        deny(()->firstBook.normalCapture(original));now.set(6001);yes(!firstBook.authentic(capture,first)&&!firstBook.authentic(setup,first));now.set(7000);
        Path root=Files.createTempDirectory("trust-epoch-synthetic-");
        try(Jdbc db=new Jdbc(root.resolve("pilot.sqlite"),false)){
            final Identity[] active={first};final Pack[] pack={null};final ProductHebrewTrustIssuance.Gestures[] book={new ProductHebrewTrustIssuance.Gestures(first,now::get)};
            final ProductLocalHebrewBindings.DisconnectPermit[] permit={null};
            LocalHebrewPilotSqliteCore core=new LocalHebrewPilotSqliteCore(db,new LocalHebrewPilotSqliteCore.Evidence(){
                public Environment current()throws Exception{return new Environment(active[0],pack[0],true);}
                public boolean authenticLocal(Gesture g,Identity expected)throws Exception{return permit[0]!=null?g==permit[0].gesture()&&expected.same(permit[0].identity())&&permit[0].currentForRetirement():book[0].authentic(g,expected);}
                public Witness originalWitness(String meeting){return null;}
            },first);core.initializeNew();LocalHebrewPilotAuthorization a=ctrl(core);
            Gesture grant=book[0].localTap(Action.ENABLE_LOCAL,null,0);State stage=a.beginSetup(grant);
            pack[0]=new Pack(first,PACK,digest('c'),MODEL,AAR);State receipt=a.completeSetup(stage);
            yes(receipt.identity.same(first)&&ProductHebrewTrustIssuance.coldActive(owner,core.epochStatus()).same(first));
            yes(!ProductHebrewTrustIssuance.retirementRecorded(owner,first,core.epochStatus()));permit[0]=book[0].disconnect();yes(!book[0].authentic(grant,first)&&permit[0].identity().same(first));a.revoke(permit[0].gesture());
            yes(core.epochStatus().retired==1&&core.epochStatus().observed==1);yes(ProductHebrewTrustIssuance.retirementRecorded(owner,first,core.epochStatus()));
            deny(()->ProductHebrewTrustIssuance.coldActive(owner,core.epochStatus()));
            deny(()->core.current());
            ProductHebrewTrustIssuance.Tap regrant=new ProductHebrewTrustIssuance.Tap(now.get());
            Identity second=ProductHebrewTrustIssuance.regrantCandidate(owner,core.epochStatus(),regrant,now.get());yes(second.authorityEpoch==2);
            deny(()->ProductHebrewTrustIssuance.regrantCandidate(owner,core.epochStatus(),regrant,now.get()));
            // Candidate is not ACTIVE until existing SQLite setup commit.
            deny(()->ProductHebrewTrustIssuance.coldActive(owner,core.epochStatus()));
            permit[0]=null;active[0]=second;pack[0]=null;book[0]=new ProductHebrewTrustIssuance.Gestures(second,now::get);
            State next=a.beginSetup(book[0].localTap(Action.ENABLE_LOCAL,null,0));pack[0]=new Pack(second,SECOND,digest('d'),MODEL,AAR);State secondReceipt=a.completeSetup(next);
            yes(ProductHebrewTrustIssuance.coldActive(owner,core.epochStatus()).same(second)&&!book[0].authentic(grant,first));
            a.invalidateExact(first);yes(secondReceipt.same(a.snapshot())&&core.current().identity.same(second));yes(!ProductHebrewTrustIssuance.retirementRecorded(owner,first,core.epochStatus()));
            core.holdUnknownPilot();yes(!ProductHebrewTrustIssuance.retirementRecorded(owner,second,core.epochStatus()));deny(()->ProductHebrewTrustIssuance.coldActive(owner,core.epochStatus()));
            deny(()->ProductHebrewTrustIssuance.regrantCandidate(owner,core.epochStatus(),new ProductHebrewTrustIssuance.Tap(now.get()),now.get()));
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.delete(p);}catch(IOException e){throw new UncheckedIOException(e);}});}}
        System.out.println("ProductHebrewTrustIssuance checks="+checks+" actual host SQLite + synthetic build/gesture evidence PASS");
    }
}
