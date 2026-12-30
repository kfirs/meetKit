package com.inpersonmeetkit.app;
import java.util.*;
import static com.inpersonmeetkit.app.SelectedFinishedAacLab.*;
/** Independently pinned collector expectations vs Java domain key. Synthetic-only. */
public final class SelectedAacVersionKeyParityTest {
 static final String PREFIX="f1800000-0000-4000-8000-0000000000",MANIFEST="59dd6c1d36ce02ec14824d075ed9d1de2a738c66d4047af1da77f806f1805a50";
 static Item item(String tail,String sha,long n)throws Exception{String id=PREFIX+tail;return new Item(id,id+".m4a",sha,n);}
 static void test(String meeting,String expected,Item... vals)throws Exception{Set<String> permitted=new HashSet<>();for(Item i:vals)permitted.add(i.sha);Selection s=bindSynthetic(PREFIX+"01",PREFIX+meeting,MANIFEST,Arrays.asList(vals),permitted,true,true,true,true,true,"he");if(!expected.equals(s.key))throw new AssertionError();}
 public static void main(String[] args)throws Exception{
  test("10","69003e6a32ed9552d7e853049703e3c7aad42c3d3b483d139f0bef8b4a7e91f0",item("11","97243abbb19ea7ea29a044575aecde12347133a47c66e1f21bc61c86151177f7",105413));
  test("20","51a26ec07fd1a7ac5e57871b1950b81c61451451b79d44da2dab6ad07347fc2c",item("21","59b5b27431be78c22a1dad5c91d2563f15b8e982782b754657915315c426b438",425644),item("22","6186cd20f5cad8d4127e5bd4a2a770d66c48f6f0d7cd5692f3a8f4aaeb7eb6fc",424915));
  test("30","b4f815f9a8af1dea7199225638e3fb126e097ed62d6a84b2fb4177618e977598",item("31","4525f85b23ea2dabf3162a67b39140b3eeb9b741c2d9b03be625bbb78e52e1e6",1126));
  System.out.println("SYNTHETIC_SELECTION_KEY_PARITY checks=3");
 }
}
