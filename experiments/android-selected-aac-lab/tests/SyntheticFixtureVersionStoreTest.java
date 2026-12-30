package com.inpersonmeetkit.app;
import java.io.*;import java.nio.file.*;import java.util.*;import static com.inpersonmeetkit.app.SelectedFinishedAacLab.*;
public class SyntheticFixtureVersionStoreTest {
 static int checks;interface Call{void run()throws Exception;}static void needTest(boolean b){if(!b)throw new AssertionError();checks++;}static void reject(Call c)throws Exception{try{c.run();throw new AssertionError();}catch(IOException expected){checks++;}}
 static Selection bind(String owner,Item i)throws Exception{return bindSynthetic(owner,"f1000000-0000-4000-8000-000000000002",digest(new byte[]{9}),Arrays.asList(i),Collections.singleton(i.sha),true,true,true,true,true,"he");}
 public static void main(String[] args)throws Exception{
  Path dir=Files.createTempDirectory("fixture-version-only");String owner="f1000000-0000-4000-8000-000000000001",aid="f1000000-0000-4000-8000-000000000003";Item i=new Item(aid,aid+".m4a",digest(new byte[]{1}),1);Selection s=bind(owner,i);SyntheticFixtureVersionStore store=new SyntheticFixtureVersionStore(dir.toFile().getCanonicalFile());SyntheticFixtureVersionStore.Authority a=new SyntheticFixtureVersionStore.Authority();a.select(s);
  needTest(store.reopen(s,a)==null);Result good=new Result(s.key,Arrays.asList(new Segment(aid,16000L,"synthetic only")),16000);needTest(store.commit(s,a,good)==good);needTest(store.commit(s,a,good)==good);
  Result read=store.reopen(s,a);needTest(read.frames==16000&&read.segments.get(0).text.equals("synthetic only")&&!read.productRuntimeAvailable);
  Selection reconstructed=bind(owner,i);a.select(reconstructed);needTest(store.reopen(reconstructed,a).key.equals(s.key));reject(()->store.reopen(s,a));reject(()->store.commit(reconstructed,a,new Result(s.key,Arrays.asList(new Segment(aid,16000L,"different")),16000)));
  Selection other=bind("f1000000-0000-4000-8000-000000000099",i);a.select(other);needTest(store.reopen(other,a)==null);reject(()->store.commit(other,a,good));a.cancel();reject(()->store.reopen(other,a));
  a.select(reconstructed);Path exact=dir.resolve(reconstructed.key+".ready");byte[] bytes=Files.readAllBytes(exact);bytes[bytes.length-1]^=1;Files.write(exact,bytes);reject(()->store.reopen(reconstructed,a));reject(()->store.commit(reconstructed,a,good));needTest(Arrays.equals(bytes,Files.readAllBytes(exact)));Files.delete(exact);Files.delete(dir);System.out.println("SYNTHETIC_VERSION_ONLY checks="+checks);
 }
}
