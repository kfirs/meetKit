package com.inpersonmeetkit.app;
final class LivingRingDecorationTest {
    private static int n;
    private static void check(boolean yes){n++;if(!yes)throw new AssertionError("case "+n);}
    public static void main(String[] args){
        float min=1,max=0;
        for(int i=0;i<64;i++){
            float fixed=LivingRingDecoration.outerFraction(i,0),peak=LivingRingDecoration.outerFraction(i,1);
            check(fixed>=.325f&&fixed<=.452f&&peak>=fixed&&peak<=.452f);
            check(LivingRingDecoration.outerFraction(i,-1)==fixed&&LivingRingDecoration.outerFraction(i,2)==peak);
            check(LivingRingDecoration.outerFraction(i,Float.NaN)==fixed);
            min=Math.min(min,fixed);max=Math.max(max,fixed);
        }
        check(max-min>.05f);
        check(LivingRingDecoration.outerFraction(19,0)==LivingRingDecoration.outerFraction(19,0));
        for(int i:new int[]{-1,64}){try{LivingRingDecoration.outerFraction(i,0);throw new AssertionError("invalid ray");}catch(IllegalArgumentException yes){n++;}}
        String[] exact=EvidenceChipPresentation.labels("3 photos · 2 notes · 1 highlights");
        check(exact.length==3&&exact[0].equals("3 photos")&&exact[1].equals("2 notes")&&exact[2].equals("1 highlights"));
        check(EvidenceChipPresentation.labels("0 photos · 0 notes · 0 highlights").length==3);
        String[] total=EvidenceChipPresentation.labels("4 saved items");check(total.length==1&&total[0].equals("4 saved items"));
        for(String bad:new String[]{null,"","Unknown","1 note","1 photos · 2 notes","1 photos · 2 notes · 3 highlights · fake","-2 photos · 0 notes · 0 highlights"," 1 saved items","99999999999 saved items","2147483648 saved items","01 saved items","999 photos · 2 notes · 0 highlights"})check(EvidenceChipPresentation.labels(bad).length==0);
        System.out.println("Living ring decoration and evidence chips: "+n+" checks passed");
    }
}
