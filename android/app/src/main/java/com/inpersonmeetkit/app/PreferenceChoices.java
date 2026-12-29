package com.inpersonmeetkit.app;

import java.util.*;

/** Bounded immutable view of a draft. No storage or external connections; stale modal
 * callbacks cannot select from a replacement draft. A null result means ignore. */
final class PreferenceChoices {
    static final class Option {
        final String value,label;
        final boolean selected;
        private Option(String value,String label,boolean selected){this.value=value;this.label=label;this.selected=selected;}
        String description(){return selected?label+", selected":label;}
    }
    final ProductPreferences snapshot;
    final boolean agent;
    final List<Option> options;
    PreferenceChoices(ProductPreferences snapshot,boolean agent){
        this.snapshot=Objects.requireNonNull(snapshot);
        this.agent=agent;
        ArrayList<Option> items=new ArrayList<>();
        if(agent){
            items.add(new Option("",agentLabel(""),snapshot.selected.isEmpty()));
            for(String name:snapshot.names)items.add(new Option(name,name,name.equals(snapshot.selected)));
        }else{
            for(String value:new String[]{"manual","he","en","mixed"})
                items.add(new Option(value,ProductPreferences.languageLabel(value),value.equals(snapshot.language)));
        }
        options=Collections.unmodifiableList(items);
    }
    static String agentLabel(String name){return name.isEmpty()?"No default (local only)":name;}
    ProductPreferences choose(ProductPreferences current,Option selected){
        if(current!=snapshot||selected==null||!options.contains(selected))return null;
        if(selected.selected)return current;
        return agent?current.choose(selected.value,current.language):current.choose(current.selected,selected.value);
    }
}
