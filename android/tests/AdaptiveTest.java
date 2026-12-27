package com.rafaeltechhub.myxiaomirouter;

import java.util.Arrays;

public class AdaptiveTest {
    static void require(boolean condition) {
        if (!condition) throw new AssertionError();
    }
    public static void main(String[] args) throws Exception {
        Adaptive.Sample ok = new Adaptive.Sample(0, 18, 2);
        Adaptive.Sample poor = new Adaptive.Sample(5, 18, 2);
        Adaptive.Sample[][] reports = {{ok, ok, ok, ok}, {ok, ok, ok, ok}};
        require(Adaptive.assess(reports)==0);
        reports[1][0]=poor;
        require(Adaptive.assess(reports)==-1);
        reports[1][1]=poor;
        require(Adaptive.assess(reports)==2);
        reports[0][3]=poor;
        require(Adaptive.assess(reports)==-1);
        Adaptive.Controller c = new Adaptive.Controller();
        require(c.decide(2,0)==-1);
        require(c.decide(2,300000)==2);
        c.adjusted=2;
        c.changed=300000;
        require(c.decide(1,310000)==-1);
        require(c.decide(1,320000)==-1);
        require(c.decide(0,900000)==-1);
        require(c.decide(0,1200000)==-1);
        require(c.decide(0,1500000)==0);
        Adaptive.Sample sample=Adaptive.parse(Arrays.asList(10.,16.,14.),4);
        require(sample.loss==25 && sample.latency==14 && sample.jitter==4);
    }
}
