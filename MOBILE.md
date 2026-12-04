# WealthIntel AI mobile app

Installable Progressive Web App hosted at https://dinesh0401.github.io/wealth-Intel/.

## Android
Open the URL in Chrome (not an embedded chat browser). Tap Install app, or use Chrome's menu → Install app / Add to Home screen. Open the new home-screen icon. No APK or Play Store package has been created. Browser install eligibility depends on device and browser support.

## Offline and online
After the shell is successfully installed/cached during an online visit, calculators and local research inputs can run offline. News, NAV feeds, embedded market widgets and scheduled reports need internet; market data is not cached by the service worker. A paper experiment is stored locally by the existing app. Calculator values may reset when reloaded. No broker token belongs in this public app.

## Release and verification
Run `node --test tests/*.test.cjs`. Mobile tests cover manifest scope, shell assets, offline fallback, cache cleanup and exclusion of external/API requests. Bump the service-worker cache version whenever releasing new shell assets. Actual install/standalone/offline behavior needs a physical-device check in Chrome. The separate private live broker viewer still requires a secure running server and approved broker access.
