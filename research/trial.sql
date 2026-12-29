-- Проект аналитической витрины. SQLite, время в секундах UTC.
-- Строк в этих таблицах при поставке нет. Окно [t0, t0+604800).
CREATE TABLE IF NOT EXISTS exposure (
 experiment TEXT NOT NULL, visitor TEXT NOT NULL, variant TEXT NOT NULL,
 t0 INTEGER NOT NULL, channel TEXT, branch TEXT, free_slots INTEGER CHECK(free_slots >= 0),
 PRIMARY KEY(experiment, visitor)
);
CREATE TABLE IF NOT EXISTS event_log (
 event_id TEXT PRIMARY KEY NOT NULL, experiment TEXT NOT NULL, visitor TEXT NOT NULL,
 kind TEXT NOT NULL, event_at INTEGER NOT NULL, received_at INTEGER NOT NULL, booking_id TEXT,
 FOREIGN KEY(experiment, visitor) REFERENCES exposure(experiment,visitor),
 CHECK (kind NOT IN ('confirmed','cancelled','attended') OR booking_id IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS event_by_visitor ON event_log(experiment,visitor,event_at);
CREATE TABLE IF NOT EXISTS cutoff (fixed INTEGER PRIMARY KEY CHECK(fixed=1), as_of INTEGER NOT NULL);
CREATE VIEW IF NOT EXISTS visit_7d AS
SELECT x.experiment,x.visitor,x.variant,x.t0,x.channel,x.branch,x.free_slots,
       MAX(CASE WHEN e.kind='confirmed' THEN 1 ELSE 0 END) AS confirmed,
       MAX(CASE WHEN e.kind='lead' THEN 1 ELSE 0 END) AS lead,
       MAX(CASE WHEN e.kind='cancelled' THEN 1 ELSE 0 END) AS cancelled,
       MAX(CASE WHEN e.kind='attended' THEN 1 ELSE 0 END) AS attended
FROM exposure x CROSS JOIN cutoff c
LEFT JOIN event_log e ON e.experiment=x.experiment AND e.visitor=x.visitor
 AND e.event_at>=x.t0 AND e.event_at<x.t0+604800 AND e.received_at<=c.as_of
WHERE x.t0+604800<=c.as_of
GROUP BY x.experiment,x.visitor,x.variant,x.t0,x.channel,x.branch,x.free_slots;
CREATE VIEW IF NOT EXISTS conversion_7d AS
SELECT experiment,variant,COUNT(*) AS participants,SUM(confirmed) AS converted,
  1.0*SUM(confirmed)/COUNT(*) AS cr, SUM(lead) AS with_lead, SUM(attended) AS with_visit,
  SUM(cancelled) AS with_cancel FROM visit_7d GROUP BY experiment,variant;
