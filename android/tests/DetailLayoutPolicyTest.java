package com.inpersonmeetkit.app;
public final class DetailLayoutPolicyTest {
    public static void main(String[] args){
        check(360,1,true);check(359,1,false);check(320,1,false);check(360,1.06f,false);
        check(360,1.05f,true);check(360,1.3f,false);check(720,2,false);check(720,1,true);
        check(360,Float.NaN,false);check(360,Float.POSITIVE_INFINITY,false);check(360,0,false);check(0,1,false);
        System.out.println("DETAIL_LAYOUT_POLICY:12 PASS");
    }
    private static void check(int width,float font,boolean expected){if(DetailLayoutPolicy.compactRows(width,font)!=expected)throw new AssertionError("layout");}
}
