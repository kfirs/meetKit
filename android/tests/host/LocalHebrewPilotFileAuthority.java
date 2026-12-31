package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.channels.*;
import java.nio.file.*;
import java.nio.file.attribute.*;
import java.security.MessageDigest;
import java.util.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/**
 * POSIX host-only synthetic transactional private authority/journal fixture.
 * Not in Android source set. No network/owner credential/signing provider.
 * Exact trusted Evidence injected; this file neither authenticates an app
 * nor creates an original capture witness. Never use with real recordings.
 * Copy-on-write metadata under OS file lock, fsync file+directory and durable
 * pending marker; any uncertain marker holds cold, never auto-cleared.
 */
final class LocalHebrewPilotFileAuthority implements Authority, Journal {
    private static final int MAGIC=0x4d4d5041, SCHEMA=1, MAX_BYTES=256*1024, MAX_NONCES=2048;
    private static final Set<PosixFilePermission> DIR=PosixFilePermissions.fromString("rwx------");
    private static final Set<PosixFilePermission> FILE=PosixFilePermissions.fromString("rw-------");
    interface Evidence {
        Environment current()throws Exception;
        // Read-only, verified event evidence. This adapter atomically consumes
        // the nonce itself; external provider must not consume separately.
        boolean authenticLocal(Gesture gesture,Identity expected)throws Exception;
        Witness originalWitness(String meeting)throws Exception;
    }
    enum Point { PENDING_SYNCED, TEMP_SYNCED, STATE_RENAMED, MARKER_CLEARED }
    interface Fault {void at(Point point)throws Exception;}
    private final Path root,metadata,lock,marker;
    private final Identity bound;private final Evidence evidence;private final Fault fault;
    private volatile boolean poisoned;
    private static void need(boolean b)throws IOException{if(!b)throw new IOException("local_pilot_fixture_held");}
    private static boolean sameBinding(Identity a,Identity b){
        return a!=null&&b!=null&&a.owner.equals(b.owner)&&a.installation.equals(b.installation)&&a.packageName.equals(b.packageName)
            &&a.artifactSha.equals(b.artifactSha)&&a.signerSha.equals(b.signerSha);
    }
    private static boolean exists(Path p)throws IOException{
        try{Files.readAttributes(p,BasicFileAttributes.class,LinkOption.NOFOLLOW_LINKS);return true;}
        catch(NoSuchFileException absent){return false;}
    }
    private static void dir(Path p)throws IOException{
        need(p.isAbsolute()&&p.equals(p.normalize())&&p.equals(p.toRealPath())&&Files.isDirectory(p,LinkOption.NOFOLLOW_LINKS)
            &&Files.getPosixFilePermissions(p,LinkOption.NOFOLLOW_LINKS).equals(DIR));
    }
    private static void regular(Path p)throws IOException{
        need(Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS)&&p.equals(p.toRealPath())
            &&Files.getPosixFilePermissions(p,LinkOption.NOFOLLOW_LINKS).equals(FILE)
            &&((Number)Files.getAttribute(p,"unix:nlink",LinkOption.NOFOLLOW_LINKS)).longValue()==1);
    }
    private static void syncDir(Path p)throws IOException{try(FileChannel c=FileChannel.open(p,StandardOpenOption.READ)){c.force(true);}}
    private static void create(Path p)throws IOException{Files.createFile(p,PosixFilePermissions.asFileAttribute(FILE));regular(p);}
    private static void write(Path p,byte[] bytes)throws IOException{
        regular(p);
        try(FileChannel c=FileChannel.open(p,StandardOpenOption.WRITE,LinkOption.NOFOLLOW_LINKS)){
            need(c.size()==0);java.nio.ByteBuffer b=java.nio.ByteBuffer.wrap(bytes);
            while(b.hasRemaining())need(c.write(b)>0);
            c.force(true);need(c.size()==bytes.length);
        }
        regular(p);
    }
    private static byte[] read(Path p)throws IOException{
        regular(p);long n=Files.size(p);need(n>0&&n<=MAX_BYTES);
        byte[] bytes=new byte[(int)n];
        try(InputStream in=Files.newInputStream(p,LinkOption.NOFOLLOW_LINKS)){
            new DataInputStream(in).readFully(bytes);need(in.read()==-1);
        }
        regular(p);need(Files.size(p)==n);return bytes;
    }
    private static byte[] hash(byte[] b)throws Exception{return MessageDigest.getInstance("SHA-256").digest(b);}
    private static void identity(DataOutputStream o,Identity i)throws IOException{
        o.writeUTF(i.owner);o.writeUTF(i.installation);o.writeUTF(i.packageName);o.writeUTF(i.artifactSha);o.writeUTF(i.signerSha);o.writeLong(i.authorityEpoch);
    }
    private static Identity identity(DataInputStream i)throws IOException{
        return new Identity(i.readUTF(),i.readUTF(),CHANNEL,i.readUTF(),i.readUTF(),i.readUTF(),i.readLong());
    }
    private static void state(DataOutputStream o,State s)throws IOException{
        o.writeBoolean(s!=null);if(s==null)return;
        o.writeLong(s.revision);o.writeUTF(s.phase.name());o.writeBoolean(s.identity!=null);if(s.identity!=null)identity(o,s.identity);
        o.writeBoolean(s.pack!=null);if(s.pack!=null){o.writeUTF(s.pack.packInstallId);o.writeUTF(s.pack.receiptSha);}
    }
    private static State state(DataInputStream i)throws IOException{
        if(!i.readBoolean())return null;long rev=i.readLong();
        Phase p;try{p=Phase.valueOf(i.readUTF());}catch(IllegalArgumentException bad){throw new IOException("local_pilot_fixture_held");}
        Identity owner=i.readBoolean()?identity(i):null;
        Pack pack=i.readBoolean()?new Pack(owner,i.readUTF(),i.readUTF(),MODEL,AAR):null;
        need(rev>0);return decodeJournalMetadata(rev,p,owner,pack);
    }
    private static boolean meetingAction(Action a){return a==Action.NORMAL_CAPTURE_START||a==Action.TRANSCRIBE_LOCAL||a==Action.REOPEN_LOCAL;}
    private static final class Event {
        final String nonce,meeting;final Action action;final long epoch,stateRevision;
        Event(String nonce,Action action,String meeting,long epoch,long stateRevision)throws Exception{
            this.nonce=id(nonce);need(action!=null&&epoch>0&&stateRevision>=0);
            need(meetingAction(action)==(meeting!=null));this.meeting=meeting==null?null:id(meeting);
            this.action=action;this.epoch=epoch;this.stateRevision=stateRevision;
        }
        boolean capture(CaptureAdmission a){return a!=null&&action==Action.NORMAL_CAPTURE_START&&nonce.equals(a.beginNonce)
            &&meeting.equals(a.meeting)&&epoch==a.authorityEpoch&&stateRevision==a.activationRevision;}
    }
    private static final class Data {
        final Identity binding;final long sequence,observed,retired;final boolean held;final State state;final SortedMap<String,Event> events;
        Data(Identity b,long sequence,long observed,long retired,boolean held,State state,Collection<Event> events)throws Exception{
            need(b!=null&&sequence>=0&&observed>=b.authorityEpoch&&retired>=0&&retired<=observed&&events!=null&&events.size()<=MAX_NONCES);
            this.binding=b;this.sequence=sequence;this.observed=observed;this.retired=retired;this.held=held;this.state=state;
            need(state==null||state.revision>0&&(state.identity==null||sameBinding(b,state.identity)&&state.identity.authorityEpoch<=observed));
            TreeMap<String,Event> map=new TreeMap<>();
            long rev=state==null?0:state.revision;
            for(Event e:events)need(e!=null&&e.epoch>=b.authorityEpoch&&e.epoch<=observed&&e.stateRevision<=rev&&map.put(e.nonce,e)==null);
            this.events=Collections.unmodifiableSortedMap(map);
        }
        boolean alreadyStarted(String meeting){
            for(Event e:events.values())if(e.action==Action.NORMAL_CAPTURE_START&&meeting.equals(e.meeting))return true;
            return false;
        }
        boolean setupAt(long epoch,long revision){
            for(Event e:events.values())if(e.action==Action.ENABLE_LOCAL&&e.epoch==epoch&&e.stateRevision==revision)return true;
            return false;
        }
        Data next(long seen,long closed,boolean hold,State next,Collection<Event> consumed)throws Exception{
            need(seen>=observed&&closed>=retired&&(!held||hold));
            return new Data(binding,Math.addExact(sequence,1),seen,closed,hold,next,consumed);
        }
    }
    private static byte[] encode(Data d)throws Exception{
        ByteArrayOutputStream body=new ByteArrayOutputStream();
        try(DataOutputStream o=new DataOutputStream(body)){
            o.writeInt(MAGIC);o.writeInt(SCHEMA);identity(o,d.binding);o.writeLong(d.sequence);o.writeLong(d.observed);o.writeLong(d.retired);
            o.writeBoolean(d.held);state(o,d.state);o.writeInt(d.events.size());
            for(Event e:d.events.values()){
                o.writeUTF(e.nonce);o.writeUTF(e.action.name());o.writeBoolean(e.meeting!=null);if(e.meeting!=null)o.writeUTF(e.meeting);
                o.writeLong(e.epoch);o.writeLong(e.stateRevision);
            }
        }
        byte[] b=body.toByteArray();need(b.length+32<=MAX_BYTES);body.write(hash(b));return body.toByteArray();
    }
    private static Data decode(byte[] raw)throws Exception{
        need(raw!=null&&raw.length>32&&raw.length<=MAX_BYTES);
        byte[] body=Arrays.copyOf(raw,raw.length-32),digest=Arrays.copyOfRange(raw,raw.length-32,raw.length);
        need(MessageDigest.isEqual(hash(body),digest));
        try(DataInputStream i=new DataInputStream(new ByteArrayInputStream(body))){
            need(i.readInt()==MAGIC&&i.readInt()==SCHEMA);
            Identity binding=identity(i);long seq=i.readLong(),seen=i.readLong(),retired=i.readLong();boolean held=i.readBoolean();
            State s=state(i);int count=i.readInt();need(count>=0&&count<=MAX_NONCES);List<Event> events=new ArrayList<>(count);
            for(int n=0;n<count;n++){
                String nonce=i.readUTF();Action action;
                try{action=Action.valueOf(i.readUTF());}catch(IllegalArgumentException bad){throw new IOException("local_pilot_fixture_held");}
                String meeting=i.readBoolean()?i.readUTF():null;events.add(new Event(nonce,action,meeting,i.readLong(),i.readLong()));
            }
            need(i.read()==-1);Data d=new Data(binding,seq,seen,retired,held,s,events);
            need(Arrays.equals(raw,encode(d)));return d;
        }
    }
    /** Explicit fixture initialization only. Never recreates or recovers files.
     * Parent supplies empty private test directory, expected trusted binding. */
    static void initialize(Path root,Identity binding)throws Exception{
        dir(root);Path lock=root.resolve("owner.lock"),metadata=root.resolve("owner.bin"),pending=root.resolve("pending");
        need(!exists(lock)&&!exists(metadata)&&!exists(pending));
        try(DirectoryStream<Path> children=Files.newDirectoryStream(root)){need(!children.iterator().hasNext());}
        create(lock);create(metadata);
        write(metadata,encode(new Data(binding,0,binding.authorityEpoch,0,false,null,Collections.emptySet())));
        syncDir(root);
    }
    LocalHebrewPilotFileAuthority(Path root,Identity expected,Evidence evidence,Fault fault)throws Exception{
        dir(root);this.root=root;bound=Objects.requireNonNull(expected);this.evidence=Objects.requireNonNull(evidence);
        this.fault=fault==null?p->{}:fault;metadata=root.resolve("owner.bin");lock=root.resolve("owner.lock");marker=root.resolve("pending");
        regular(lock);regular(metadata);
    }
    interface Work<T>{T run(Data data)throws Exception;}
    private Data load()throws Exception{
        try{
            // No orphan temporary/unknown entries accepted on cold read.
            try(DirectoryStream<Path> children=Files.newDirectoryStream(root)){
                for(Path child:children)need(child.equals(lock)||child.equals(metadata)||child.equals(marker));
            }
            Data d=decode(read(metadata));need(sameBinding(bound,d.binding));return d;
        }catch(Exception failure){poisoned=true;throw failure;}
    }
    private synchronized <T>T locked(boolean holdOnly,Work<T> work)throws Exception{
        dir(root);regular(lock);need(holdOnly||!poisoned);
        try(FileChannel c=FileChannel.open(lock,StandardOpenOption.WRITE,LinkOption.NOFOLLOW_LINKS);FileLock acquired=c.tryLock()){
            need(acquired!=null);regular(lock);
            if(exists(marker)){if(holdOnly)return null;throw new IOException("local_pilot_fixture_pending");}
            Data d=load();need(holdOnly||!d.held);
            return work.run(d);
        }catch(OverlappingFileLockException e){throw new IOException("local_pilot_fixture_held");}
    }
    private void commit(Data next)throws Exception{
        // Fault before marker durability never grants an acknowledged consent.
        // After marker exists, any process death holds the next cold reader.
        Path temporary=null;
        try{
            create(marker);write(marker,new byte[]{1});syncDir(root);fault.at(Point.PENDING_SYNCED);
            temporary=Files.createTempFile(root,"metadata-",".tmp",PosixFilePermissions.asFileAttribute(FILE));
            byte[] exact=encode(next);write(temporary,exact);fault.at(Point.TEMP_SYNCED);
            regular(metadata);Files.move(temporary,metadata,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
            syncDir(root);fault.at(Point.STATE_RENAMED);
            need(Arrays.equals(read(metadata),exact));regular(marker);Files.delete(marker);syncDir(root);fault.at(Point.MARKER_CLEARED);
        }catch(Exception failure){poisoned=true;throw failure;}
        // Never delete an uncertain staged file or marker as recovery.
    }
    private Environment allowed(Data d)throws Exception{
        Environment e=evidence.current();need(e!=null&&sameBinding(bound,e.identity)&&e.identity.authorityEpoch>=Math.max(bound.authorityEpoch,d.observed)&&e.identity.authorityEpoch>d.retired);
        return e;
    }
    @Override public Environment current()throws Exception{
        return locked(false,d->{Environment a=allowed(d),b=allowed(d);need(a.identity.same(b.identity)&&(a.pack==null?b.pack==null:a.pack.same(b.pack))&&a.idle==b.idle);return b;});
    }
    @Override public State read()throws Exception{return locked(false,d->d.state);}
    @Override public boolean consume(Gesture gesture,Identity expected)throws Exception{
        if(gesture==null||gesture.source!=Source.LOCAL_OWNER_UI||expected==null)return false;
        return locked(false,d->{
            Environment e=allowed(d);need(expected.same(e.identity));
            need(meetingAction(gesture.action)==(gesture.meeting!=null));
            long revision=d.state==null?0:d.state.revision;
            if(meetingAction(gesture.action)){
                need(d.state!=null&&d.state.phase==Phase.ACTIVE&&d.state.identity.same(e.identity)&&d.state.pack.same(e.pack));
                if(gesture.action!=Action.NORMAL_CAPTURE_START)need(e.idle);
            }else if(gesture.action==Action.ENABLE_LOCAL)need(e.idle);
            if(d.events.containsKey(gesture.nonce)||gesture.action==Action.NORMAL_CAPTURE_START&&d.alreadyStarted(gesture.meeting)||!evidence.authenticLocal(gesture,expected))return false;
            Environment after=allowed(d);need(expected.same(after.identity)&&(e.pack==null?after.pack==null:e.pack.same(after.pack))&&e.idle==after.idle);
            List<Event> events=new ArrayList<>(d.events.values());
            events.add(new Event(gesture.nonce,gesture.action,gesture.meeting,expected.authorityEpoch,revision));need(events.size()<=MAX_NONCES);
            // Disconnect consumes exactly one nonce and retires exactly the
            // corresponding epoch in the SAME durable metadata commit.
            long closed=gesture.action==Action.DISCONNECT_LOCAL?Math.max(d.retired,expected.authorityEpoch):d.retired;
            commit(d.next(Math.max(d.observed,expected.authorityEpoch),closed,false,d.state,events));return true;
        });
    }
    @Override public void retire(Identity previous)throws Exception{
        locked(false,d->{
            need(sameBinding(bound,previous)&&previous.authorityEpoch<=d.observed);
            if(previous.authorityEpoch>d.retired)commit(d.next(d.observed,previous.authorityEpoch,false,d.state,d.events.values()));
            return null;
        });
    }
    @Override public void holdUnknownPilot()throws Exception{
        // Pending marker already holds cold. Otherwise create durable hold
        // even after a failed acknowledgement; never clear or infer recovery.
        locked(true,d->{if(!d.held)commit(d.next(d.observed,d.retired,true,d.state,d.events.values()));return null;});
    }
    @Override public boolean compareAndSet(long rev,State next)throws Exception{
        return locked(false,d->{
            long prior=d.state==null?0:d.state.revision;if(rev!=prior)return false;
            need(next!=null&&next.revision==Math.addExact(rev,1));
            long observed=d.observed;
            switch(next.phase){
                case PREPARING:{
                    Environment e=allowed(d);need(next.identity.same(e.identity)&&next.pack==null&&e.idle&&d.setupAt(e.identity.authorityEpoch,rev));observed=Math.max(observed,e.identity.authorityEpoch);break;
                }
                case ACTIVE:{
                    Environment e=allowed(d);need(d.state!=null&&d.state.phase==Phase.PREPARING&&d.state.identity.same(next.identity)
                        &&next.identity.same(e.identity)&&next.pack.same(e.pack)&&e.idle&&d.setupAt(e.identity.authorityEpoch,rev-1));observed=Math.max(observed,e.identity.authorityEpoch);break;
                }
                case REVOKED:{
                    need(next.identity==null&&next.pack==null);
                    if(d.state!=null&&d.state.phase==Phase.ACTIVE)need(d.state.identity.authorityEpoch<=d.retired);
                    break;
                }
                default:throw new IOException("local_pilot_fixture_held");
            }
            commit(d.next(observed,d.retired,false,next,d.events.values()));return true;
        });
    }
    @Override public Witness originalWitness(String meeting)throws Exception{
        Environment before=current();Witness w=evidence.originalWitness(id(meeting));Environment after=current();
        need(before.identity.same(after.identity)&&w!=null&&meeting.equals(w.original.meeting)&&after.identity.sameLocalOwner(w.original));
        return locked(false,d->{
            Environment current=allowed(d);Event begin=d.events.get(w.original.beginNonce);
            need(after.identity.same(current.identity)&&begin!=null&&begin.capture(w.original)
                &&bound.artifactSha.equals(w.original.artifactSha)&&bound.signerSha.equals(w.original.signerSha));
            return w;
        });
    }
}
