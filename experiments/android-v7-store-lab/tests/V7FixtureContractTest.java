package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;
import static com.inpersonmeetkit.app.V7SyntheticFixture.*;

public final class V7FixtureContractTest {
 static int checks;static void yes(boolean b){if(!b)throw new AssertionError();checks++;}
 interface Call{void run()throws Exception;}static void no(Call c)throws Exception{try{c.run();throw new AssertionError();}catch(Exception e){checks++;}}
 public static void main(String[] args)throws Exception{
  Path temp=Files.createTempDirectory("v7-fixed-fixture-");Set<String> keys=new HashSet<>();
  try{
   for(Scenario scenario:Scenario.values()){
    Prepared p=prepare(temp.toFile(),scenario,n->Files.newInputStream(Paths.get("assets").resolve(n)));
    yes(p.absent());
    LegacyTranscriptStoreAdapterSpike adapter=new LegacyTranscriptStoreAdapterSpike(new Object(),p.inputRoot,p.resultsRoot,permit->scenario.syntheticWitness());
    if(scenario==Scenario.MALFORMED){no(()->adapter.select(OWNER,scenario.meeting,true,true,true));continue;}
    Permit permit=adapter.select(OWNER,scenario.meeting,true,true,true);Selection selection=adapter.selection(permit);yes(selection.verifiedClosedAudioSet&&!selection.shareable&&keys.add(selection.key));
    for(Audio a:selection.ordered){yes(a.expectedRate==16000&&a.expectedChannels==1);try(Descriptor item=adapter.source(permit,selection).open(selection,a)){item.exactPathStillBound();hashDescriptor(item.stream(),a,()->{});item.exactPathStillBound();checks++;}}
    if(scenario==Scenario.SHORT)yes(selection.key.equals("552c88f0b79eb5197385efc751d8e3dda378168398c13c00206d2caeaa9a525e"));
    if(scenario==Scenario.LONG)yes(selection.key.equals("04b7208d685be46a9a7e6eb3f958c8bef0fc9fe41cc63bf5e3bced85361b9bee"));
    if(scenario==Scenario.SILENCE)yes(selection.key.equals("65c703b7c8c4551765ca718c71c24bb0a82aca5f49d06b989e04903d27688ffc"));
    adapter.invalidate();no(()->adapter.authority(permit).current(permit));yes(prepare(temp.toFile(),scenario,n->Files.newInputStream(Paths.get("assets").resolve(n))).absent());
   }
   yes(keys.size()==5);
   Prepared changed=prepare(temp.toFile(),Scenario.CHANGED,n->Files.newInputStream(Paths.get("assets").resolve(n)));
   try(RandomAccessFile io=new RandomAccessFile(new File(changed.input,Scenario.CHANGED.parts[0].id+".m4a"),"rw")){int first=io.read();io.seek(0);io.write(first^1);io.getFD().sync();}
   no(()->prepare(temp.toFile(),Scenario.CHANGED,n->Files.newInputStream(Paths.get("assets").resolve(n))));yes(changed.absent());
  }finally{try(java.util.stream.Stream<Path> f=Files.walk(temp)){List<Path> rows=new ArrayList<>();f.forEach(rows::add);rows.sort(Comparator.reverseOrder());for(Path p:rows)Files.deleteIfExists(p);}}
  System.out.println("V7_SYNTHETIC_FIXTURE_CONTRACT checks="+checks);
 }
}
