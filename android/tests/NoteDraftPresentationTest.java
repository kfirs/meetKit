package com.inpersonmeetkit.app;
public final class NoteDraftPresentationTest {
    private static int n;
    private static void eq(boolean expected,boolean actual){n++;if(expected!=actual)throw new AssertionError("note draft presentation case "+n);}
    public static void main(String[] a){
        eq(true,NoteDraftPresentation.matches("a","a","a","draft ","draft "));
        eq(false,NoteDraftPresentation.matches("a","b","a","draft","draft"));
        eq(false,NoteDraftPresentation.matches("a","a","b","draft","draft"));
        eq(false,NoteDraftPresentation.matches("a","a","a","draft","draft "));
        eq(false,NoteDraftPresentation.matches("a","a","a","draft","new draft"));
        eq(false,NoteDraftPresentation.matches("","","","draft","draft"));
        eq(false,NoteDraftPresentation.matches("a","a","a",null,null));
        eq(true,NoteDraftPresentation.mayCollapse(true,true,true));
        eq(false,NoteDraftPresentation.mayCollapse(false,true,true)); // paused, uncertain, changed service owner
        eq(false,NoteDraftPresentation.mayCollapse(true,false,true));
        eq(false,NoteDraftPresentation.mayCollapse(true,true,false));
        System.out.println(n+" note draft completion fence cases passed");
    }
}
