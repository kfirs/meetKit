package com.inpersonmeetkit.app;
import java.util.regex.Pattern;
/** Presentation for already-confirmed persisted journal counts only, not new evidence reads. */
final class EvidenceChipPresentation {
    private static final Pattern TYPED=Pattern.compile("(0|[1-9][0-9]{0,3}) photos · (0|[1-9][0-9]{0,3}) notes · (0|[1-9][0-9]{0,3}) highlights");
    private static final Pattern TOTAL=Pattern.compile("(0|[1-9][0-9]{0,9}) saved items");
    private EvidenceChipPresentation(){}
    static String[] labels(String observed){
        if(observed==null||observed.length()>80)return new String[0];
        // Exact existing worker output only; fallback total does not infer an evidence type.
        java.util.regex.Matcher typed=TYPED.matcher(observed);
        if(typed.matches()){
            int total=Integer.parseInt(typed.group(1))+Integer.parseInt(typed.group(2))+Integer.parseInt(typed.group(3));
            if(total<=1000)return observed.split(" · ",-1);
            return new String[0];
        }
        java.util.regex.Matcher total=TOTAL.matcher(observed);
        if(total.matches()&&Long.parseLong(total.group(1))<=Integer.MAX_VALUE)return new String[]{observed};
        return new String[0];
    }
}
