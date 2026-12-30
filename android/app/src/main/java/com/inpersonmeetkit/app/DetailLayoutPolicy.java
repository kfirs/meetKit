package com.inpersonmeetkit.app;

/** Geometry-only decision; no selection, media or transfer authority. */
final class DetailLayoutPolicy {
    private DetailLayoutPolicy(){}
    static boolean compactRows(int screenWidthDp,float fontScale){
        return screenWidthDp>=360&&Float.isFinite(fontScale)&&fontScale>=0.75f&&fontScale<=1.05f;
    }
}
