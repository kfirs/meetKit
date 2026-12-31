package com.inpersonmeetkit.app;

import java.util.*;

/** Local review-only presenter. No model grant, media open, playback, persistence or transport.
 * A future selected-detail host must validate current owner and content at every action.
 * Anonymous clusters are section-scoped estimates, never biometric identities.
 */
final class SpeakerReviewPresenter {
    static final int PAGE=20, MAX_EXAMPLE_CHARS=160;
    static final class Row {
        final SpeakerAliasModel.Key key;
        final String anonymousLabel,displayLabel,sampleText,localAlias;final int sectionNumber,speakerNumber;
        final long startFrame,endFrame;
        final boolean canListen;
        private Row(SpeakerAliasModel.Key k,int section,String alias,String a,String d,String text,SpeakerAliasModel.SampleRange p){
            key=k;sectionNumber=section;speakerNumber=k.speaker+1;localAlias=alias;anonymousLabel=a;displayLabel=d;sampleText=text;
            canListen=p!=null;startFrame=p==null?-1:p.lo;endFrame=p==null?-1:p.hi;
        }
    }
    static final class Turn {
        final String text,label;final SpeakerAlignmentPolicy.Reason reason;
        final long startFrame,endFrame;final int section;
        private Turn(String t,String l,SpeakerAlignmentPolicy.Label a,int sec){
            text=t;label=l;reason=a.reason;startFrame=a.word.lo;endFrame=a.word.hi;section=sec;
        }
    }
    private final SpeakerTimelineSidecar.Timeline timeline;
    private final SpeakerAliasModel aliases;
    private boolean retired;
    SpeakerReviewPresenter(SpeakerTimelineSidecar.Timeline t,SpeakerAlignmentPolicy.Check live)throws Exception{
        timeline=Objects.requireNonNull(t);aliases=new SpeakerAliasModel(t,live);
    }
    private void current(String exact,SpeakerAlignmentPolicy.Check gate)throws Exception{
        if(retired||gate==null||!timeline.identity.equals(exact))throw new IllegalArgumentException("speaker_selection");
        gate.current();
    }
    private int section(String id){
        for(int i=0;i<timeline.sections.size();i++)if(timeline.sections.get(i).id.equals(id))return i;
        throw new IllegalArgumentException("speaker_selection");
    }
    private String anonymous(SpeakerAliasModel.Key k){return "Section "+(section(k.segment)+1)+" · Speaker "+(k.speaker+1);}
    private String display(String exact,SpeakerAliasModel.Key k,SpeakerAlignmentPolicy.Check gate)throws Exception{
        String name=aliases.localAlias(exact,k,gate),a=anonymous(k);
        return name==null?a:a+" · "+name;
    }
    private static String truncate(String text){
        if(text.length()<=MAX_EXAMPLE_CHARS)return text;
        int end=MAX_EXAMPLE_CHARS;if(Character.isHighSurrogate(text.charAt(end-1)))end--;
        return text.substring(0,end)+"…";
    }
    private String example(SpeakerAliasModel.Key key,SpeakerAliasModel.SampleRange p,SpeakerAlignmentPolicy.Check gate)throws Exception{
        if(p==null)return "";
        int i=section(key.segment);String text=timeline.expected.segments.get(i).text;
        StringBuilder out=new StringBuilder();
        for(SpeakerAlignmentPolicy.Label l:timeline.estimatedLabels.get(i)){
            gate.current();
            if(l.speaker==key.speaker&&l.reason==SpeakerAlignmentPolicy.Reason.ESTIMATED_UNIQUE&&l.word.lo>=p.lo&&l.word.hi<=p.hi){
                if(out.length()>0)out.append(" … ");
                out.append(text,l.word.from,l.word.to);
                if(out.length()>MAX_EXAMPLE_CHARS)break;
            }
        }
        return truncate(out.toString().trim());
    }
    synchronized List<Row> page(String exact,int offset,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);List<SpeakerAliasModel.Key> keys=aliases.speakers(exact,gate);
        if(offset<0||offset>keys.size())throw new IllegalArgumentException("speaker_page");
        List<Row> rows=new ArrayList<>();
        for(int i=offset;i<Math.min(keys.size(),offset+PAGE);i++){
            gate.current();SpeakerAliasModel.Key k=keys.get(i);
            // Availability metadata only; explicit listen() is still required.
            SpeakerAliasModel.SampleRange p=aliases.availableSample(exact,k,gate);
            String alias=aliases.localAlias(exact,k,gate),a=anonymous(k);
            rows.add(new Row(k,section(k.segment)+1,alias,a,alias==null?a:a+" · "+alias,example(k,p,gate),p));
        }
        current(exact,gate);return Collections.unmodifiableList(rows);
    }
    synchronized SpeakerAliasModel.Preview listen(String exact,SpeakerAliasModel.Key key,boolean explicit,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);return aliases.preview(exact,key,explicit,gate);
    }
    synchronized boolean listenCurrent(String exact,SpeakerAliasModel.Preview preview,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);return aliases.previewCurrent(exact,preview,gate);
    }
    synchronized void name(String exact,SpeakerAliasModel.Key key,String name,boolean explicit,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);aliases.assign(exact,key,name,explicit,gate);
    }
    private static String unknown(SpeakerAlignmentPolicy.Reason reason){
        switch(reason){
            case OVERLAP:return "Unknown speaker · overlapping voices";
            case TIMING_UNAVAILABLE:return "Unknown speaker · timing unavailable";
            case SPEAKER_BOUNDARY:return "Unknown speaker · speaker change";
            case WEAK_COVERAGE:return "Unknown speaker · uncertain match";
            default:return "Unknown speaker · no match";
        }
    }
    synchronized List<Turn> turns(String exact,int section,int offset,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);
        if(section<0||section>=timeline.sections.size())throw new IllegalArgumentException("speaker_page");
        List<SpeakerAlignmentPolicy.Label> labels=timeline.estimatedLabels.get(section);
        if(offset<0||offset>labels.size())throw new IllegalArgumentException("speaker_page");
        String id=timeline.sections.get(section).id,text=timeline.expected.segments.get(section).text;
        Map<Integer,SpeakerAliasModel.Key> keys=new HashMap<>();
        for(SpeakerAliasModel.Key k:aliases.speakers(exact,gate))if(k.segment.equals(id))keys.put(k.speaker,k);
        List<Turn> out=new ArrayList<>();
        for(int i=offset;i<Math.min(labels.size(),offset+PAGE);i++){
            gate.current();SpeakerAlignmentPolicy.Label l=labels.get(i);
            SpeakerAliasModel.Key k=keys.get(l.speaker);
            String label=k==null?unknown(l.reason):display(exact,k,gate);
            out.add(new Turn(truncate(text.substring(l.word.from,l.word.to)),label,l,section+1));
        }
        current(exact,gate);return Collections.unmodifiableList(out);
    }
    synchronized void retire(){retired=true;aliases.retire();}
}
