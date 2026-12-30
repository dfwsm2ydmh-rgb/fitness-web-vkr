CREATE TABLE IF NOT EXISTS lesson (
 id INTEGER PRIMARY KEY, day TEXT NOT NULL, start TEXT NOT NULL, title TEXT NOT NULL,
 coach TEXT NOT NULL, room TEXT NOT NULL, address TEXT NOT NULL,
 capacity INTEGER NOT NULL CHECK(capacity>=0), version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS offer (
 lesson_id INTEGER NOT NULL REFERENCES lesson, version INTEGER NOT NULL,
 price INTEGER NOT NULL CHECK(price>=0), terms TEXT NOT NULL,
 PRIMARY KEY(lesson_id,version)
);
CREATE TABLE IF NOT EXISTS booking (
 id INTEGER PRIMARY KEY, visitor TEXT NOT NULL, experiment TEXT NOT NULL,
 lesson_id INTEGER NOT NULL, version INTEGER NOT NULL, state TEXT NOT NULL
 CHECK (state IN ('confirmed','cancelled','attended')),
 FOREIGN KEY(lesson_id,version) REFERENCES offer(lesson_id,version),
 FOREIGN KEY(experiment,visitor) REFERENCES exposure(experiment,visitor)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_place ON booking(visitor,lesson_id)
 WHERE state IN ('confirmed','attended');
CREATE TABLE IF NOT EXISTS receipt (
 visitor TEXT NOT NULL, request_id TEXT NOT NULL, lesson_id INTEGER NOT NULL,
 version INTEGER NOT NULL, booking_id INTEGER NOT NULL REFERENCES booking,
 PRIMARY KEY(visitor,request_id)
);

CREATE TABLE IF NOT EXISTS alternative(
 visit_id TEXT PRIMARY KEY, episode TEXT NOT NULL, visitor TEXT NOT NULL,
 origin INTEGER NOT NULL REFERENCES lesson, destination INTEGER NOT NULL REFERENCES lesson,
 available INTEGER NOT NULL CHECK(available>0), offered_at INTEGER NOT NULL, picked_at INTEGER,
 booking_id INTEGER UNIQUE REFERENCES booking, CHECK(origin<>destination)
);
CREATE TABLE IF NOT EXISTS crm_receipt(
 event_id TEXT PRIMARY KEY, booking_id INTEGER NOT NULL REFERENCES booking,
 state TEXT NOT NULL, outcome TEXT NOT NULL
);
