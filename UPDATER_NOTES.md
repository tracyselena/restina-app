# One-click updating (parked, not released)

Branch `updater`, local only. Not on main, not pushed. Start again only when asked.

## Where it stands
- Code done in eyecare.py, plus sign_release.sh and tests/test_update.py. 19 tests pass.
- Version is still 1.0.0 here. Raise it when this is released.
- Signing key: ~/.restina-signing/private.pem (public half beside it). Never commit it. Back it up.

## Tested on a throwaway copy with a local server
- 0.0.0 updated itself to 1.0.1 and reopened from the same place.
- No first-open warning and no App Management block seen. No quarantine flag.
- Tampered download: refused, old copy kept running.
- Server unreachable: old copy kept running.

## Not tested
- A real GitHub release download.
- An update that falls due during a break.
- Whether macOS asks again for browser control permission after an update.

## Each release
GitHub release with assets named Restina.dmg and Restina.dmg.sig (sh sign_release.sh),
then change restina.app/version. 1.0.0 has no updater, so its users update by hand once.
