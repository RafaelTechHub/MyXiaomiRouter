package com.rafaeltechhub.myxiaomirouter;

public class WanLabelsTest {
    public static void main(String[] args){
        String policy="Prefer WAN1 · WAN2 backup";
        assert WanLabels.display(policy,"WAN1 · $Fiber","WAN2 · WAN1").equals(
            "Prefer WAN1 · $Fiber · WAN2 · WAN1 backup");
        assert WanLabels.display("WAN12 / MYWAN1 / WAN1_loss","A","B").equals("WAN12 / MYWAN1 / WAN1_loss");
        assert WanLabels.display(policy,"WAN1","WAN2").equals(policy);
        System.out.println("WAN display tests passed");
    }
}
