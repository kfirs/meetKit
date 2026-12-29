package com.inpersonmeetkit.app;

import android.util.AtomicFile;
import org.json.*;
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.CharacterCodingException;
import java.security.MessageDigest;
import java.text.Normalizer;
import java.util.*;

/**
 * Disabled experiment: private local-only display names per current owner/meeting/source.
 * Not registered with any Activity, provider, agent, transcript or capture caller.
 * Authority adapter MUST pin the current selection for the full lease; caller input is not authority.
 * App single process only. No name-bearing export or speaker assignment capability.
 */
final class LocalParticipantRoster {
    private static final Object WRITER = new Object();
    private static final String SCHEMA = "meetmekit-local-participants-v1";
    private static final int MAX_BYTES = 65536, MAX_PEOPLE = 32, MAX_NAME = 80;
    interface Authority { Lease acquire(Scope selected) throws Exception; }
    interface Lease extends AutoCloseable {
        /** Trusted adapter must keep owner/source/meeting current for life of lease, including commit. */
        boolean current(Scope scope) throws Exception;
        void close() throws Exception;
    }
    static final class Scope {
        final String owner, meeting, source;
        Scope(String owner,String meeting,String source)throws IOException{
            this.owner=uuid(owner);this.meeting=uuid(meeting);this.source=uuid(source);
        }
        public boolean equals(Object other){
            if(!(other instanceof Scope))return false; Scope s=(Scope)other;
            return owner.equals(s.owner)&&meeting.equals(s.meeting)&&source.equals(s.source);
        }
        public int hashCode(){return Objects.hash(owner,meeting,source);}
    }
    static final class Person {
        final String id,name;
        Person(String id,String name)throws IOException{this.id=uuid(id);this.name=clean(name);}
    }
    static final class Snapshot {
        final Scope scope;final long revision;final List<Person> people;
        private Snapshot(Scope scope,long revision,List<Person> people)throws IOException{
            need(scope!=null&&revision>=0&&revision<Long.MAX_VALUE&&people.size()<=MAX_PEOPLE,"invalid_roster");
            TreeMap<String,Person> byId=new TreeMap<>();Set<String> byName=new HashSet<>();
            for(Person person:people)need(byId.put(person.id,person)==null&&byName.add(fold(person.name)),"duplicate_person");
            this.scope=scope;this.revision=revision;this.people=Collections.unmodifiableList(new ArrayList<>(byId.values()));
        }
    }
    private final File trustedRoot;
    LocalParticipantRoster(File trustedAppPrivateRoot)throws IOException{
        need(trustedAppPrivateRoot!=null&&trustedAppPrivateRoot.isAbsolute()&&trustedAppPrivateRoot.isDirectory(),"invalid_private_root");
        // Resolve trusted Context noBackupFilesDir once; never supplied by UI or external input.
        trustedRoot=trustedAppPrivateRoot.getCanonicalFile();
    }
    static void need(boolean ok,String code)throws IOException{if(!ok)throw new IOException(code);}
    static String uuid(String s)throws IOException{
        try{need(s!=null&&UUID.fromString(s).toString().equals(s)&&!"00000000-0000-0000-0000-000000000000".equals(s),"invalid_id");return s;}
        catch(IllegalArgumentException e){throw new IOException("invalid_id");}
    }
    static boolean space(int cp){return Character.isWhitespace(cp)||Character.isSpaceChar(cp)||cp==0x85;}
    static String clean(String input)throws IOException{
        need(input!=null&&input.length()<=512,"invalid_name");
        int start=0,end=input.length();
        while(start<end){int cp=input.codePointAt(start);if(!space(cp))break;start+=Character.charCount(cp);}
        while(end>start){int cp=input.codePointBefore(end);if(!space(cp))break;end-=Character.charCount(cp);}
        String value=Normalizer.normalize(input.substring(start,end),Normalizer.Form.NFC);
        need(value.codePointCount(0,value.length())>0&&value.codePointCount(0,value.length())<=MAX_NAME&&value.getBytes(StandardCharsets.UTF_8).length<=320,"invalid_name");
        boolean letter=false;
        for(int i=0;i<value.length();){int cp=value.codePointAt(i);i+=Character.charCount(cp);int type=Character.getType(cp);
            if(Character.isLetter(cp)){letter=true;continue;}
            need(type==Character.NON_SPACING_MARK||type==Character.COMBINING_SPACING_MARK||type==Character.ENCLOSING_MARK||
                type==Character.DECIMAL_DIGIT_NUMBER||type==Character.LETTER_NUMBER||type==Character.OTHER_NUMBER||
                " -'’׳״.()".indexOf(cp)>=0,"invalid_name");
        }
        need(letter,"invalid_name");return value;
    }
    // Conservative locale-independent duplicate check (upper/lower expansion catches ß/SS).
    // Not asserted equal to Python Unicode casefold for every Unicode version.
    private static String fold(String s){return Normalizer.normalize(s.toUpperCase(Locale.ROOT).toLowerCase(Locale.ROOT),Normalizer.Form.NFC);}
    private static File strict(File file)throws IOException{
        need(!java.nio.file.Files.isSymbolicLink(file.toPath())&&file.getCanonicalFile().equals(file.getAbsoluteFile()),"unsafe_roster_path");return file;
    }
    private File directory()throws IOException{return strict(new File(strict(trustedRoot),"local-participants-v1"));}
    private static String key(Scope s)throws Exception{
        byte[] hash=MessageDigest.getInstance("SHA-256").digest((s.owner+"\n"+s.meeting+"\n"+s.source).getBytes(StandardCharsets.UTF_8));
        StringBuilder out=new StringBuilder();for(byte b:hash)out.append(String.format(Locale.ROOT,"%02x",b&255));return out.toString();
    }
    private File file(Scope scope,boolean create)throws Exception{
        File dir=directory();
        if(create&&!dir.exists())need(dir.mkdir(),"roster_create_failed");
        need(!dir.exists()||dir.isDirectory(),"invalid_roster_directory");
        return checkedFile(new File(dir,key(scope)+".json"));
    }
    private static File checkedFile(File f)throws IOException{
        for(String suffix:new String[]{"",".bak",".new",".test-new"}){
            File entry=strict(new File(f.getPath()+suffix));
            need(!entry.exists()||entry.isFile()&&entry.length()<=MAX_BYTES,"roster_size_or_type");
        }return f;
    }
    private static boolean anyFile(File f){return f.exists()||new File(f.getPath()+".bak").exists()||new File(f.getPath()+".new").exists()||new File(f.getPath()+".test-new").exists();}
    private static String exactString(JSONObject object,String field)throws Exception{
        Object raw=object.get(field);need(raw instanceof String,"invalid_roster");return (String)raw;
    }
    private static Snapshot decode(Scope expected,byte[] bytes)throws Exception{
        need(bytes.length<=MAX_BYTES,"roster_size_or_type");JSONObject root;
        try{
            String raw=StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString();
            root=new JSONObject(raw);
            need(root.length()==6&&SCHEMA.equals(exactString(root,"schema")),"invalid_roster");
            Scope stored=new Scope(exactString(root,"owner"),exactString(root,"meeting"),exactString(root,"source"));
            need(expected.equals(stored),"roster_scope_mismatch");
            Object rev=root.get("revision");need(rev instanceof Integer||rev instanceof Long,"invalid_roster");
            Object rawRows=root.get("people");need(rawRows instanceof JSONArray,"invalid_roster");
            JSONArray rows=(JSONArray)rawRows;need(rows.length()<=MAX_PEOPLE,"invalid_roster");
            List<Person> people=new ArrayList<>();
            for(int i=0;i<rows.length();i++){
                Object rawRow=rows.get(i);need(rawRow instanceof JSONObject,"invalid_roster");
                JSONObject row=(JSONObject)rawRow;need(row.length()==2,"invalid_roster");
                String name=exactString(row,"name");Person person=new Person(exactString(row,"id"),name);
                need(person.name.equals(name),"invalid_roster");people.add(person);
            }
            Snapshot result=new Snapshot(expected,((Number)rev).longValue(),people);
            // Android JSONObject accepts some noncanonical input. No valid prefix/duplicate/type coercion,
            // alternate escapes, whitespace, reordered keys, or trailing bytes are canonical writes.
            need(Arrays.equals(bytes,encode(result)),"noncanonical_roster");return result;
        }catch(JSONException|CharacterCodingException e){throw new IOException("invalid_roster");}
    }
    // Deterministic field order and exact Unicode UTF-8 across Android/JVM JSON implementations.
    // All interpolated strings are already validated UUID/schema or normalized names whose
    // allowlist excludes quote, backslash, and control characters. No arbitrary strings here.
    private static byte[] encode(Snapshot s)throws Exception{
        StringBuilder b=new StringBuilder();
        b.append("{\"schema\":\"").append(SCHEMA).append("\",\"owner\":\"").append(s.scope.owner)
            .append("\",\"meeting\":\"").append(s.scope.meeting).append("\",\"source\":\"").append(s.scope.source)
            .append("\",\"revision\":").append(s.revision).append(",\"people\":[");
        boolean first=true;for(Person person:s.people){
            if(!first)b.append(',');first=false;
            b.append("{\"id\":\"").append(person.id).append("\",\"name\":\"").append(person.name).append("\"}");
        }
        byte[] bytes=b.append("]}").toString().getBytes(StandardCharsets.UTF_8);
        need(bytes.length<=MAX_BYTES,"roster_size_or_type");return bytes;
    }
    private static Snapshot readFile(Scope scope,File f)throws Exception{
        checkedFile(f);if(!anyFile(f))return new Snapshot(scope,0,Collections.emptyList());
        return decode(scope,new AtomicFile(f).readFully());
    }
    private static void current(Lease lease,Scope scope)throws Exception{need(lease!=null&&lease.current(scope),"roster_selection_unavailable");}
    Snapshot read(Scope scope,Authority authority)throws Exception{
        need(scope!=null&&authority!=null,"roster_selection_unavailable");
        try(Lease lease=authority.acquire(scope)){
            synchronized(WRITER){current(lease,scope);Snapshot result=readFile(scope,file(scope,false));current(lease,scope);return result;}
        }
    }
    enum Action {ADD,RENAME,DELETE}
    Snapshot change(Scope scope,long expected,Action action,String participant,String name,boolean explicit,Authority authority)throws Exception {
        need(explicit&&scope!=null&&authority!=null&&action!=null&&expected>=0,"roster_selection_unavailable");
        if(action==Action.ADD)need(participant==null,"participant_id_generated_locally");
        else uuid(participant);
        if(action==Action.DELETE)need(name==null,"invalid_name");else clean(name);
        try(Lease lease=authority.acquire(scope)){
            synchronized(WRITER){
                current(lease,scope); Snapshot prev=readFile(scope,file(scope,false));
                need(prev.revision==expected,"stale_roster_revision");
                TreeMap<String,Person> people=new TreeMap<>();for(Person person:prev.people)people.put(person.id,person);
                switch(action){
                    case ADD: String id=UUID.randomUUID().toString();need(!people.containsKey(id),"participant_id_collision");people.put(id,new Person(id,name));break;
                    case RENAME: need(people.containsKey(participant),"unknown_participant");people.put(participant,new Person(participant,name));break;
                    case DELETE: need(people.remove(participant)!=null,"unknown_participant");break;
                }
                Snapshot next=new Snapshot(scope,Math.addExact(prev.revision,1),new ArrayList<>(people.values()));
                byte[] bytes=encode(next);current(lease,scope);
                File dest=file(scope,true);AtomicFile atomic=new AtomicFile(dest);FileOutputStream out=atomic.startWrite();boolean completed=false;
                try{out.write(bytes);out.getFD().sync();current(lease,scope);atomic.finishWrite(out);completed=true;}
                finally{if(!completed)atomic.failWrite(out);}
                // No optimistic in-memory state; if write/readback ambiguous, return error, reopen authority.
                byte[] observed=new AtomicFile(checkedFile(dest)).readFully();
                need(Arrays.equals(bytes,observed),"roster_write_outcome_unknown");current(lease,scope);
                return decode(scope,observed);
            }
        }
    }
}
