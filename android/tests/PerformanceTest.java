package com.rafaeltechhub.myxiaomirouter;

public class PerformanceTest {
    public static void main(String[] args) {
        Performance.Report r=new Performance.Report();
        for(int i=0;i<3;i++)for(int j=0;j<3;j++){
            Performance.Reading s=new Performance.Reading();
            r.rows[i][j]=s;
            assert Double.isNaN(s.loss());
            assert Double.isNaN(s.jitter());
            s.sent=6;
            for(double v:new double[]{1,2,3,4,5,6})s.replies.add(v+(i==1&&j<2?30:0));
            assert s.loss()==0 && s.jitter()==1;
        }
        assert r.delay(1,0)==30;
        assert r.advice().contains("queue");
        r.rows[1][0].replies.clear();
        assert Double.isNaN(r.delay(1,0));
    }
}
