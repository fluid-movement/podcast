- 2026-12-07T08:46:52Z claude-code: Implemented, ready for check: feed includes every lesson with an MP3 (state reported in --json items), percent-encoded enclosure URLs, XML control-char stripping, atom self link, validated episode numbers, ffprobe failures name the lesson.

- 2026-12-07T08:48:04Z claude-code: Implemented, ready for check: site file names now slugged so enclosure URL matches the uploaded object (rclone test with awkward name added); rebased on main, 56 tests pass.

- 2026-12-07T08:49:15Z claude-code: Check failed: site/object key uses _slug(lesson.slug) but lesson_collisions (project.py) only checks raw-slug out_path, build_dir and GUID. Lessons '01 Intro.md' and '01-intro.md' with identical MP3 bytes both map to episodes/elasticsearch/01-intro-0967115f28.mp3 (two items, different GUIDs, same enclosure URL; build_site copies one over the other). Fix: add the site key to the collision check (or use the raw slug/ a collision-free key in rel_url) and add a test. Other criteria looked fine; pytest 56 passed, go test/vet ok.

- 2026-12-07T08:50:08Z claude-code: Implemented, ready for check: lesson_collisions now also flags lessons sharing the series/slugged file name, with test.
