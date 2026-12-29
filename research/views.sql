CREATE UNIQUE INDEX p1 ON positions(site_id);
CREATE UNIQUE INDEX p2 ON positions(domain);
CREATE UNIQUE INDEX l1 ON legal(inn);
CREATE UNIQUE INDEX l2 ON legal(site_id);
CREATE UNIQUE INDEX f1 ON reports(inn,year);
CREATE UNIQUE INDEX m1 ON crux(site_id,device);
CREATE UNIQUE INDEX e1 ON evidence(site_id,code);
DROP VIEW IF EXISTS site_review;
CREATE VIEW site_review AS
SELECT s.site_id,s.domain,s.segment,l.inn,b.revenue,b.net_income,
       m.lcp_s AS mob_lcp_s,d.lcp_s AS pc_lcp_s
FROM positions s LEFT JOIN legal l ON s.site_id=l.site_id
LEFT JOIN reports b ON l.inn=b.inn AND b.year=2025
LEFT JOIN crux m ON m.site_id=s.site_id AND m.device='Mobile'
LEFT JOIN crux d ON d.site_id=s.site_id AND d.device='Desktop';
