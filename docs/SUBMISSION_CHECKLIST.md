# Final submission checklist

## Repository

- [x] MIT `LICENSE` at the repository root.
- [x] Public GitHub repository with source, reports, build instructions, and
      QNX 8.0 evidence.
- [x] QNX SDP/QSTI binaries, license keys, passwords, audio/video masters,
      and compiled `bin`/`bin-qnx` outputs are not committed.
- [x] `make test` and `make verify` pass.
- [x] No personal email address, absolute host path, secret, or QNX official
      binary is present in the tracked tree.

## Video

- [ ] Public YouTube video, under 3 minutes (current cut: about 2:12).
- [ ] YouTube title and description copied from `docs/SUBMISSION_COPY.md`.
- [ ] Thumbnail uploaded from `video/thumbnail_1280x720.jpg`.
- [ ] Video is **Public**, not Private or Unlisted.
- [ ] Video description uses the final public repository URL and the final
      YouTube URL; replace `PUBLISHED_YOUTUBE_URL` in `SUBMISSION_COPY.md`.

## Devpost

- [ ] Category selected: **Automotive & Mobility** (or the closest available
      category; this is user-space safety software, not a QNX driver/DDK).
- [ ] Copy all fields from `docs/SUBMISSION_COPY.md`.
- [ ] Add the YouTube URL and public GitHub URL.
- [ ] Confirm the project builds for or runs on QNX 8.0.
- [ ] Keep the honest SIL/QEMU statement: guest timings, not silicon
      memory-bus characterization.
- [ ] Never claim a real LLM is in the loop; the current planner is an
      adversarial mock for fault injection.

## Final local commands

```bash
make test
make verify
git status --short
```
