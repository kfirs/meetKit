package com.inpersonmeetkit.app;
import java.util.*;
final class PreferenceChoicesTest {
    static int checks;
    static void check(boolean yes){checks++;if(!yes)throw new AssertionError("choice "+checks);}
    public static void main(String[] args){
        ProductPreferences saved=ProductPreferences.empty();
        PreferenceChoices empty=new PreferenceChoices(saved,true);
        check(empty.options.size()==1&&empty.options.get(0).selected);
        check(empty.options.get(0).description().equals("No default (local only), selected"));
        ProductPreferences draft=saved.add("FixtureAgent").add("סוכן א");
        PreferenceChoices agents=new PreferenceChoices(draft,true);
        check(agents.options.size()==3&&agents.options.get(0).selected);
        check(agents.options.get(1).description().equals("FixtureAgent"));
        ProductPreferences selected=agents.choose(draft,agents.options.get(1));
        check(selected.selected.equals("FixtureAgent")&&selected.language.equals("manual"));
        check(draft.selected.isEmpty()&&saved.names.isEmpty()); // selected only returns a new draft
        check(agents.choose(selected,agents.options.get(2))==null); // stale modal cannot retarget a new draft
        check(agents.choose(ProductPreferences.decode(draft.encode()),agents.options.get(1))==null); // identity, not merely equal bytes
        check(agents.choose(draft,new PreferenceChoices(draft,true).options.get(1))==null); // stale/foreign option
        check(agents.choose(draft,null)==null);
        PreferenceChoices again=new PreferenceChoices(selected,true);
        check(again.options.get(1).selected&&again.options.get(1).description().endsWith(", selected"));
        check(again.choose(selected,again.options.get(1))==selected);
        PreferenceChoices languages=new PreferenceChoices(selected,false);
        check(languages.options.size()==4&&languages.options.get(0).selected);
        ProductPreferences hebrew=languages.choose(selected,languages.options.get(1));
        check(hebrew.language.equals("he")&&hebrew.selected.equals("FixtureAgent"));
        check(selected.language.equals("manual"));
        PreferenceChoices local=new PreferenceChoices(hebrew,true);
        ProductPreferences localDraft=local.choose(hebrew,local.options.get(0));
        check(localDraft.selected.isEmpty()&&localDraft.language.equals("he"));
        check(new PreferenceChoices(localDraft,false).options.get(1).selected);
        check(localDraft.encode().equals(ProductPreferences.decode(localDraft.encode()).encode()));
        ProductPreferences max=ProductPreferences.empty();
        for(int i=0;i<ProductPreferences.MAX_AGENTS;i++)max=max.add("Agent "+i);
        PreferenceChoices bounded=new PreferenceChoices(max,true);
        check(bounded.options.size()==9&&bounded.options.get(8).label.equals("Agent 7"));
        try{bounded.options.clear();throw new AssertionError("mutable options");}catch(UnsupportedOperationException yes){checks++;}
        System.out.println("PreferenceChoices: "+checks+" checks passed");
    }
}
