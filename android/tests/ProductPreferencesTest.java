package com.inpersonmeetkit.app;
import java.util.*;
final class ProductPreferencesTest {
    static int checks;
    static void check(boolean value){checks++;if(!value)throw new AssertionError("check "+checks);}
    static void invalid(Runnable f){checks++;try{f.run();}catch(IllegalArgumentException e){return;}throw new AssertionError("expected invalid");}
    public static void main(String[] args){
        ProductPreferences blank=ProductPreferences.empty();
        check(blank.selected.isEmpty()&&blank.names.isEmpty()&&blank.language.equals("manual"));
        check(ProductPreferences.decode(blank.encode()).encode().equals(blank.encode()));
        ProductPreferences list=blank.add("Dot").add("סוכן א").add("Other-agent");
        check(list.selected.isEmpty());check(list.names.size()==3);
        ProductPreferences saved=list.choose("סוכן א","he");
        ProductPreferences reopened=ProductPreferences.decode(saved.encode());
        check(reopened.selected.equals("סוכן א")&&reopened.language.equals("he")&&reopened.names.equals(saved.names));
        check(reopened.remove("סוכן א").selected.isEmpty());check(reopened.remove("Dot").selected.equals("סוכן א"));
        check(reopened.choose("","en").selected.isEmpty());check(reopened.choose("Dot","mixed").language.equals("mixed"));
        check(saved.add("Fourth").selected.equals("סוכן א"));
        invalid(()->list.add("Dot"));invalid(()->list.add("https://example.org"));invalid(()->list.add("abc?secret=1"));
        invalid(()->list.add("name\nsecret"));invalid(()->list.add("name\u202Eother"));invalid(()->list.add(" "));
        invalid(()->list.choose("missing","he"));invalid(()->list.choose("Dot","auto"));
        for(String malformed:Arrays.asList("he\nDot\nOther","xx\n\n","he\nDot\nDot\nDot","he\nDot\nhttps://x","he\nDot\nDot\n")){
            check(ProductPreferences.decode(malformed).encode().equals(blank.encode()));
        }
        ProductPreferences max=blank;for(int i=0;i<ProductPreferences.MAX_AGENTS;i++)max=max.add("Agent "+i);
        final ProductPreferences full=max;invalid(()->full.add("Ninth"));check(full.selected.isEmpty());
        for(String lang:Arrays.asList("he","en","mixed","manual")){
            check(ProductPreferences.languageAvailability(lang).length()>0);
        }
        check(ProductPreferences.agentEligibility("local").contains("local only"));
        check(ProductPreferences.agentEligibility("uploaded (server accepted: synthetic)").contains("no verified agent handoff"));
        check(ProductPreferences.agentEligibility("processing").contains("unavailable"));
        System.out.println("ProductPreferences: "+checks+" checks passed");
    }
}
