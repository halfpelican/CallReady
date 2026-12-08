# C-23: call screening, the alert notification and the end of a call: what Android documents (S5-1)

Date: 2026-12-08
Decided by: Benjamin, for the three rulings of 8 December 2026 recorded below. Two points are still his to rule. The findings themselves choose nothing
Researched by: `docs-researcher` for S5-1
Status: Findings, with three rulings by Benjamin on 8 December 2026. Two points wait for a test on the phone
Affects: CR-03, and through the alert CR-04 (its tap) and CR-05 (its follow-up); SPEC sections 6, 8 and 9; the backlog's S5-4 line; the demo calls table in `demo-data/README.md`; S5-2, S5-3, S5-4, S5-5, S6-3, S6-4. The research wrote no file but this note, and ran no build, emulator, device or git command

## What was asked

SPEC section 6 ends with five things to verify before the caller alert is built. Below they are marked **SPEC**: question 1; the first part of question 2; two parts of question 5 (the permission flow, and whether the alert shows over the incoming-call screen); and question 6. Everything else was added for S5-2 to S5-5.

1. **SPEC.** Does screening fire for numbers in the phone's contacts, and what permission or condition changes that? Added: for each Android version from 10 to 17.
2. **SPEC:** how long does the service have to respond? Added: what happens if it does not, and does answering "allow" first and working afterwards keep the service alive long enough for a Room lookup and a notification?
3. The call-screening role: how it is requested, what the user sees, what happens when another app holds it, whether it can be lost, and what the app can detect.
4. What the service is given for a withheld, private or unknown number.
5. The notification. **SPEC:** the permission flow on Android 13 and later, and whether the alert shows over the incoming-call screen. Added: the channel importance or category needed for that heads-up; whether a full-screen intent is needed or allowed on Android 14 and later; what Android 15, 16 and 17 changed for notifications posted from the background.
6. **SPEC.** Whether the end of a call can be detected without extra sensitive permissions. Added: what the SPEC's fallback (a follow-up 10 minutes after the alert) needs.
7. Anything in Android 15, 16 or 17 that restricts a `CallScreeningService`, background starts from it, or a tap on its notification opening an activity.
8. How to simulate incoming calls for S5-4, including a withheld number, and what cannot be simulated.
9. Google Play policy, only as it bears on the manifest and permissions.

Build facts: `minSdk = 29`, `targetSdk = 37` (`android/app/build.gradle.kts`). Benjamin's phone runs Android 16. Its USB port is broken, so every step on the phone is over wireless debugging (C-22, E5), and a run with Wi-Fi off cannot be watched over adb ("Points for the SPEC and the backlog", item 5).

## How this was read

- Every page and source file was read on 8 December 2026.
- developer.android.com and source.android.com pages were fetched in the Markdown form the sites serve. None showed a "Last updated" date in that form, so no page date is given. Where a page's own text names a version or a date, that is given. The support.google.com policy pages showed no date either.
- Each statement carries one label:
  - **Documented**: an official page says it. The sentence is quoted exactly; code formatting is kept as code formatting.
  - **Source**: AOSP code does it. Read on `main` and, where it matters, at the `android-16.0.0_r1` tag (the first Android 16 source release; the build on Benjamin's phone is not recorded) or an older tag; the file's blob is given. This is the code's behaviour, not a documented promise, and a phone maker can change it.
  - **Inferred**: follows from documented or source statements. What it follows from is named.
  - **Test**: reading does not settle it. S5-4 runs it on the emulator or on the phone.
- Example numbers are the project's synthetic ACMA numbers from `demo-data/README.md`: 0491 570 156 (+61491570156), (03) 7010 2481, and 0491 570 006, which the README's demo calls table lists as "Unknown number, never saved".

## The findings most likely to change S5-2 and S5-3

1. **A withheld call may never reach the service at all.** Documented: such calls "are not provided to the `CallScreeningService`". Source: no code that skips them was found in what was read, which is `CallScreeningServiceFilter.java` and `ParcelableCallUtils.java` at the Android 16 tag and on `main`, and the first part of `CallsManager.java` on `main` only; other files were not searched. In what was read, the details handed to the service carry a null number instead. The two disagree, and only a real withheld call on the phone settles it (finding 4). If the documentation holds, SPEC section 6's third row cannot be met by the screening service.
2. **After "allow", Telecom lets go of the service at once, and the documentation does not promise the work that follows will run.** Source: Telecom unbinds the service in the same step that records the "allow". Documented: a service that is only bound is destroyed when its last client unbinds; a cached process "may receive limited or no execution time"; on Android 14 and later a cached process is frozen 10 seconds after it becomes cached. S5-3 needs a way to stay active while it looks up and notifies, or measured proof that the work always finishes in time (finding 2).
3. **Holding the role grants the notification permission, by source.** The role's definition in PermissionController grants `POST_NOTIFICATIONS` on API 33 and later, and the `SYSTEM_ALERT_WINDOW` app-op. S5-2's permission flow may then need no separate notification prompt once the role is held. Test (finding 3, finding 5a).
4. **Numbers saved in the phone's own address book are screened only with `READ_CONTACTS`, from Android 11; never on Android 10.** Documented on the current `CallScreeningService` reference, which gives no version limit, and on the Android 11 feature page; that Android 12 to 15 and 17 follow the same rule is inferred (finding 1). For Android 10, source only, at the `android-10.0.0_r1` tag. And, documented, a heads-up notification "only appears if the device is unlocked" (findings 1 and 5b).

## Findings

### 1. Calls from numbers in the phone's contacts

**Documented**

- The `CallScreeningService` reference: "Only calls where the `handle` `scheme` is `PhoneAccount.SCHEME_TEL` are passed for call screening. Further, only calls which are not in the user's contacts are passed for screening, unless the `CallScreeningService` has been granted `Manifest.permission.READ_CONTACTS` permission by the user. For outgoing calls, no post-dial digits are passed."
- Android 11 features, "CallScreeningService updates": "If a `CallScreeningService` holds the `READ_CONTACTS` permission, the app is notified when there are incoming calls from, or outgoing calls to, a number in the user's contacts."
- The "Screen calls" guide: "Devices that run Android 10 (API level 29) or higher allow your app to identify calls from numbers that aren't in the user's address book as potential spam calls."
- `READ_CONTACTS` is "Protection level: dangerous" (`Manifest.permission` reference), so it is a runtime permission the user grants and can revoke.

**Source, by version**

| Android | What Telecom does for a caller in the phone's contacts | Where read |
|---|---|---|
| 10 | Never binds the role holder. `boolean contactExists = info != null && info.contactExists;` then `if (!contactExists) {` leads to `bindDefaultDialerAndUserChosenService();`. No `READ_CONTACTS` check exists | `CallScreeningServiceController.java`, `android-10.0.0_r1`, blob 5b1971e5 |
| 11 | Skips the role holder only when the caller is a contact and the app lacks the permission: `if (priorStageResult.contactExists && (!hasReadContactsPermission())) {` | `CallScreeningServiceFilter.java`, `android-11.0.0_r1`, blob 1e52c5a9 |
| 16 | The same line. The file is identical to `main` | `CallScreeningServiceFilter.java`, `android-16.0.0_r1` and `main`, blob efac87d1 |
| 12 to 15, 17 | Tags not read | (see Inferred) |

`hasReadContactsPermission()` treats the carrier's and the default dialer's packages as holding it, and checks `READ_CONTACTS` for any other package (source, same file).

**Inferred**

- Android 12 to 15 and 17 follow the Android 11 rule: the current reference page states it with no version limit, and the code at the Android 11 and 16 tags and on `main` is the same. Not read at those tags.
- "In the user's contacts" means the phone's own contacts database, which Telecom looks up itself (`contactExists`, source). CallReady's Room contacts play no part.
- So on Benjamin's Android 16 phone: a recruiter saved only in CallReady is screened with no extra permission. A recruiter whose number is also saved in the phone's address book gets no alert unless `READ_CONTACTS` is granted. On an Android 10 phone such a recruiter never gets an alert.
- With `READ_CONTACTS` held, the service is also bound for outgoing calls to contacts (the Android 11 sentence). It is bound for outgoing calls to non-contacts in any case (finding 2).

**Test**: S5-4 items 3 and 4.

### 2. How long the service has, and the work after `respondToCall`

**Documented: the limit**

- Class overview: "For incoming calls, the `CallScreeningService` must call `respondToCall(Call.Details,CallResponse)` within 5 seconds of being bound to indicate to the platform whether the call should be blocked or not. Your app must do this even if it is primarily performing caller ID operations and not screening calls."
- `onScreenCall`: "A `CallScreeningService` must respond to a call within 5 seconds. After this time, the framework will unbind from the `CallScreeningService` and ignore its response."
- `respondToCall`: "For incoming calls, a `CallScreeningService` MUST call this method within 5 seconds of `onScreenCall(Call.Details)` being invoked by the platform." The page counts the 5 seconds from binding in one place and from `onScreenCall` in another.
- "It is important to perform screening operations in a timely matter as the user's device will not begin ringing until the response is received (or the timeout is hit)."
- `respondToCall`: "Calls to this method are ignored unless the `Call.Details.getCallDirection()` is `Call.Details.DIRECTION_INCOMING`."
- The service is bound for outgoing calls too: "Telecom will bind to a single app chosen by the user which implements the `CallScreeningService` API when there are new incoming and outgoing calls."

**Source: the limit**

- The timeout is a setting with a 5-second default: `return get(contentResolver, "call_screening_timeout", 5000L /* 5 seconds */);` (`Timeouts.java`, `main`, blob ee182500).
- It times the whole filtering stage, not the app alone: `IncomingCallFilterGraph` schedules `mTimeoutsAdapter.getCallScreeningTimeoutMillis(mContext.getContentResolver())`. Its starting result allows the call (`setShouldAllowCall(true)`); on timeout it reports `mListener.onCallFilteringComplete(mCall, mCurrentResult, true);` (`main`, blob a606a4d2). So a service that never answers delays ringing by up to 5 seconds and the call still rings.
- Android 10 used 4.5 seconds overall and 2 seconds for the carrier's stage (`CALL_FILTERING_TIMED_OUT = 4500`, `CARRIER_CALL_FILTERING_TIMED_OUT = 2000`, `android-10.0.0_r1`, blob 5b1971e5).
- `onScreenCall` runs on the app's main thread. The framework's binder posts it to `new Handler(Looper.getMainLooper())` with `mHandler.obtainMessage(MSG_SCREEN_CALL, args).sendToTarget();` (`frameworks/base` `CallScreeningService.java`, `main`, blob d1d16ff8). The reference page does not say which thread.

**Source: what Telecom does after the response**

- Telecom binds with `Context.BIND_AUTO_CREATE | Context.BIND_FOREGROUND_SERVICE` `| Context.BIND_SCHEDULE_LIKE_TOP_APP` (`CallScreeningServiceHelper.java`, `main`, blob fa436d4c).
- When the app answers "allow", Telecom's `allowCall` records it and its `finally` block runs `unbindCallScreeningService();` first (`CallScreeningServiceFilter.java`, `android-16.0.0_r1` and `main`, blob efac87d1). So the binding ends as soon as Telecom has the answer.

**Documented: what happens to the app once unbound**

- Bound services: "When the last client unbinds from the service, the system destroys the service, unless the service was started using `startService()`."
- Bound services: "If you let your service be started and bound, then when the service starts, the system *doesn't* destroy the service when all clients unbind. Instead, you must explicitly stop the service by calling `stopSelf()` or `stopService()`."
- Process lifecycle: "Since cached processes can be killed by the system at any time, apps should cease all work while in the cached state." And: "Starting in Android 13, an app process may receive limited or no execution time until it enters one of the above active lifecycle states." The same page gives a `BroadcastReceiver` that starts a thread and returns as "A common example of a process lifecycle bug".
- Process lifecycle: "A **service process** is one holding a `Service` that has been started with the `startService()` method."
- Android 14, all apps: "Shortly after an app process enters a cached state, background work is disallowed, until a process component re-enters an active state of the lifecycle."
- source.android.com, cached apps freezer, under "In Android 14 (API level 34) and higher, the cached apps freezer includes the following robust behaviors:": "App processes in the cached state are frozen 10 seconds after entering the cached state."
- No page read names `CallScreeningService` in this context or sets a limit specific to work after `respondToCall`. The limits above are the general ones for a process with no active component.

**Inferred**

- Answering "allow" and then working leaves the work in a process that Telecom no longer holds up. Unless an activity of CallReady's is visible or another component is active, the service is destroyed and the process becomes cached. From then on the work is unreliable by the documentation: on Android 14 and later it has at most about 10 seconds before freezing (if the phone keeps AOSP's timing), may get "limited or no execution time" from Android 13, and may be killed at any time.
- A Room query and a `notify()` normally take far less than 10 seconds. The first call in a cold process also loads libphonenumber's metadata and opens the database; Stage 1's note asks for that first-call latency to be measured on the phone. Not measured.
- The work must not be cancelled when the service is destroyed: at unbind if the service has not been started, or when it is stopped if it has.
- Ways to keep the process active while the work runs, each resting on the documentation quoted. None is chosen here:
  1. **Make the service a started service for the length of the work** (`startService` on itself, `stopSelf` after `notify`). Documented: a started-and-bound service is not destroyed at unbind, and a started service makes a service process, which is not cached. Not established: whether CallReady may start a service at that moment. Android 8's background service limits forbid a background app from starting one; the same page counts an app as foreground when "Another foreground app is connected to the app, either by binding to one of its services". Whether Telecom's binding counts is not stated. If the start must happen while Telecom is still bound, it may have to come before `respondToCall`, not after it. That ordering is a reading of the hard rule ("It always responds "allow" first, then notifies.") for Benjamin. Test.
  2. **Hand the work to an expedited WorkManager job.** Documented: "The system immediately executes expedited work, provided that the system's current workload enables it to do so", within a quota "based on the standby bucket and process importance". It adds scheduling delay before the notification. Test.
  3. **Look up before answering.** The `CallScreeningService` reference: "A `CallScreeningService` may choose to perform local database lookups to help determine if a call should be screened or not; care should be taken to ensure the timeout is not repeatedly hit, causing delays in the incoming call flow." Ringing waits for the answer. This conflicts with the hard rule as written in the root `CLAUDE.md`: "It always responds "allow" first, then notifies."
  4. **Start a foreground service.** Not established. It turns on the same open question as option 1, whether CallReady counts as in the background while Telecom is bound, and on the exemptions quoted in finding 7. Test, beside option 1.

**Test**: S5-4 items 5 to 7.

### 3. The call-screening role

**Documented**

- Request: the `CallScreeningService` reference gives `roleManager.createRequestRoleIntent(RoleManager.ROLE_CALL_SCREENING)` passed to `startActivityForResult`. `RoleManager.createRequestRoleIntent`: "If the role is granted, the `resultCode` will be `Activity.RESULT_OK`, otherwise it will be `Activity.RESULT_CANCELED`."
- The role: `ROLE_CALL_SCREENING`, "The name of the call screening and caller id role.", value `"android.app.role.CALL_SCREENING"`.
- Availability: "The list of available roles might change with a system app update, so apps should not make assumption about the availability of roles. Instead, they should always query if the role is available using `isRoleAvailable(String)` before trying to do anything with it."
- Qualifying: "To qualify for a role, an application must meet certain requirements, including defining certain components in its manifest." The manifest entry from the `CallScreeningService` reference: a `<service>` with `android:permission="android.permission.BIND_SCREENING_SERVICE"` and an intent filter for `android.telecom.CallScreeningService`. `BIND_SCREENING_SERVICE` "Must be required by a `CallScreeningService`, to ensure that only the system can bind to it." (Protection level: signature|privileged.)
- One app: "Telecom will bind to a single app chosen by the user".
- Loss: "Upon becoming a role holder, the application may be granted certain privileges that are role specific. When the application loses its role, these privileges will also be revoked."
- What the app can check: the `RoleManager` reference lists three public methods only, `createRequestRoleIntent`, `isRoleAvailable` and `isRoleHeld` ("Check whether the calling application is holding a particular role."). No public callback for losing a role is listed.

**Source: the role's definition** (PermissionController `roles.xml`: `android-16.0.0_r1` blob 78017c32; `android-13.0.0_r1` blob 2c86711c; `main` blob 3d858a9c)

- The role is exclusive, `showNone` is set, and `overrideUserWhenGranting` is true. Its effect was not traced.
- Required component: a service with permission `android.permission.BIND_SCREENING_SERVICE` and action `android.telecom.CallScreeningService`.
- Granted with it: `<permission-set name="notifications" />`, defined as `POST_NOTIFICATIONS` with `minSdkVersion="33"`; and `<app-op-permission name="android.permission.SYSTEM_ALERT_WINDOW" />`. The same lines are at the Android 13 and 16 tags. Older tags were not found at the paths tried.

**Source: what the user sees** (strings on `main`, blob 82c7889c; the phone maker may change this UI)

- Title: "Set %1$s as your default caller ID & spam app?", with CallReady's label in place of `%1$s`. Description: "No permissions needed". Button: "Set as default".
- A list of qualifying apps, with a "None" entry first when the role allows it (`if (mRole.shouldShowNone()) {`, `RequestRoleFragment.java`, blob 97ed74c0).
- A "Don’t ask again" box, shown only after one earlier denial: `dontAskAgainCheck.setVisibility(isDeniedOnce ? View.VISIBLE : View.GONE);` (same file).
- The role's name in Settings: "Default caller ID & spam app" (short: "Caller ID & spam app").

**Source: how the request ends** (`RequestRoleActivity.java`, `main`, blob 0c3ea341)

- Already the holder: `setResult(RESULT_OK)` with no dialog.
- "Don’t ask again" chosen before: the activity finishes with no dialog and sets no result. That the caller then gets `RESULT_CANCELED` is inferred from the documented result codes.
- App does not qualify (for example a malformed service entry): finishes with no dialog.

**Source: another app holds it, and the default dialer**

- Exclusive, so granting it to CallReady takes it from the current holder.
- While the role holder is not the default dialer, Telecom binds only the role holder's screening service, not the default dialer's. `CallsManager.setUpCallFilterGraph` takes the holder from `getRoleManagerAdapter().getDefaultCallScreeningApp(userHandle)`; under `if ((userChosenPackageName != null)` `&& (!userChosenPackageName.equals(defaultDialerPackageName))) {` it adds that app's filter, and only in the `else` branch the default dialer's (`main`, blob 22b28b5d). The carrier's filter runs first in either case.

**Inferred**

- If the phone's dialer does its own spam or caller-ID screening through its `CallScreeningService`, taking the role switches that off while CallReady holds it. Whether Benjamin's dialer works that way is not established. Test.
- The role can be lost when the user picks another app in Settings, when another app's request is granted, and on uninstall. CallReady learns of it only by calling `isRoleHeld` when it runs: on app open, and before relying on the alert.
- Hibernation: the documentation counts "Apps that have a service or content provider bound by another app on the device or the OS" as app usage, so each screened call keeps CallReady from hibernating. Whether hibernation would remove the role is not documented.

### 4. What the service gets for withheld, private and unknown numbers

**Documented**

- "Calls with a `Call.Details.getHandlePresentation()` of `TelecomManager.PRESENTATION_RESTRICTED`, `TelecomManager.PRESENTATION_UNKNOWN`, `TelecomManager.PRESENTATION_UNAVAILABLE` or `TelecomManager.PRESENTATION_PAYPHONE` presentation are not provided to the `CallScreeningService`." (`CallScreeningService` reference.)
- The values (`TelecomManager`):
  - `PRESENTATION_ALLOWED`: "Indicates that the address or number of a call is allowed to be displayed for caller ID."
  - `PRESENTATION_RESTRICTED`: "Indicates that the address or number of a call is blocked by the other party."
  - `PRESENTATION_UNKNOWN`: "Indicates that the address or number of a call is not specified or known by the carrier."
  - `PRESENTATION_UNAVAILABLE`: "Indicates that the address or number of a call is unavailable."
  - `PRESENTATION_PAYPHONE`: "Indicates that the address or number of a call belongs to a pay phone."
- What the service is given: "The `Call.Details` instance provided to a call screening service will only have the following properties set. The rest of the `Call.Details` properties will be set to their default value or `null`." The list: `getCallDirection()`, `getCallerNumberVerificationStatus()`, `getConnectTimeMillis()`, `getCreationTimeMillis()`, `getHandle()`. `getHandle()` returns "The handle (e.g., phone number) to which the `Call` is currently connected."
- Only `tel:` calls are screened (quoted in finding 1).

**Source**

- The details built for the service carry the number only when presentation is allowed, and pass the presentation on: `Uri handle = call.getHandlePresentation() == TelecomManager.PRESENTATION_ALLOWED ?` `call.getHandle() : null;` and `.setHandlePresentation(call.getHandlePresentation())` (`ParcelableCallUtils.toParcelableCallForScreening`, `android-16.0.0_r1` blob 5764a9c1, and `main`).
- No skip for these presentations was found. The string `PRESENTATION` does not occur in `CallScreeningServiceFilter.java` (`android-16.0.0_r1` and `main`). No presentation check is in `CallsManager.onSuccessfulIncomingCall` or `setUpCallFilterGraph` (`main`; only the first part of that long file was visible, and it holds both methods). Other files were not searched.
- Calls from self-managed connection services skip filtering in `onSuccessfulIncomingCall` (`main`).

**Inferred**

- The documentation and the source disagree for withheld calls. Either the service is never bound for them (documentation), or it is bound with `getHandle()` null and the presentation set (source). Only a real withheld call on the phone settles which holds there.
- If the documentation holds, no `CallScreeningService` can alert on a withheld call, and SPEC section 6's third row cannot be met this way. What to do then is Benjamin's to rule; options are under "Points for the SPEC and the backlog".
- If the source holds, the existing matcher already treats a null number as withheld (`LocalCallerMatcher`, step 2). Building the null path costs nothing either way.
- An unknown number (not in the phone's contacts, presentation allowed) arrives as a `tel:` URI. Whether the network sends it as 0491 570 156 or +61491570156 is not documented; the S1-3 normaliser handles both.
- Which string to pass the matcher: `Uri.getSchemeSpecificPart()` "Decodes escaped octets"; `Uri.toString()` "Returns the encoded string representation of this URI". The normaliser accepts either; it decodes percent-encoding itself.
- A recruiter calling through a messaging app's own voice calling is not a `tel:` call, or is self-managed, so it never reaches CallReady.

**Test**: S5-4 items 8 and 9.

### 5. The notification

#### 5a. The permission on Android 13 and later

**Documented**

- "Android 13 (API level 33) and higher supports a runtime permission for sending non-exempt (including Foreground Services (FGS)) notifications from an app: `POST_NOTIFICATIONS`." It is "Protection level: dangerous".
- "If a user installs your app on a device that runs Android 13 or higher, your app's **notifications are off by default**."
- "If your app targets Android 13 or higher, your app has complete control over when the permission dialog is displayed."
- "If the user selects the **don't allow** option, your app can't send notifications unless it qualifies for an exemption. All notification channels are blocked, except for a few specific roles." The page does not name the roles.
- "Before your app sends a notification, confirm whether the user has enabled notifications for your app. To do so, call `areNotificationsEnabled()`."
- Requesting permissions: "Additionally, if the user taps Deny for a specific permission more than once during your app's lifetime of installation on a device, the user will no longer see the system permissions dialog if your app requests that permission again. The user's action implies "don't ask again," and is considered a permanent denial."
- Hibernation (target and device 12 or later): "Your app's runtime permissions are reset."
- Test commands are on the notification permission page, for example `adb shell pm revoke PACKAGE_NAME android.permission.POST_NOTIFICATIONS` with `clear-permission-flags ... user-set` and `user-fixed`.

**Source**: the role grants `POST_NOTIFICATIONS` on API 33 and later (finding 3).

**Inferred**

- On Android 10 to 12 (API 29 to 32) there is no notification prompt; the manifest entry is harmless there.
- An order for S5-2: request the role first; then check `areNotificationsEnabled()`; show the notification prompt only if still needed. Whether a role grant overrides an earlier "Don't allow" (`overrideUserWhenGranting`) was not traced. Whether losing the role takes the notification permission with it is not established. Test.

#### 5b. A heads-up over the incoming-call screen

**Documented**

- "Beginning with Android 5.0, notifications can briefly appear in a floating window called a *heads-up notification*. This behavior is normally for important notifications that the user needs to know about immediately, and it only appears if the device is unlocked."
- Among the conditions that "might trigger" one: "The notification channel has high importance on devices running Android 8.0 (API level 26) and higher."
- The channel table: "**Urgent** Makes a sound and appears as a heads-up notification." maps to `IMPORTANCE_HIGH`.
- "Once you submit the channel to the `NotificationManager`, you can't change the importance level. However, the user can change their preferences for your app's channels at any time."
- "Although you must set the importance or priority, the system doesn't guarantee the alert behavior. The system might adjust it based on other factors, and the user can always customize the channel's importance level."
- Lock screen: `setVisibility()` takes `VISIBILITY_PUBLIC`, `VISIBILITY_SECRET` or `VISIBILITY_PRIVATE`; with `VISIBILITY_PRIVATE` "only basic information, such as the notification's icon and the content title, shows on the lock screen."
- Android 15: "This feature reduces the appearance, sound volume and vibration intensity for repetitive notifications for up to two minutes." (notification cooldown).

**Inferred**

- The channel for the alert is created with `IMPORTANCE_HIGH`, once; a mistake later means a new channel ID.
- On a locked phone the alert is not a heads-up, from "it only appears if the device is unlocked". It still goes to the drawer: "All notifications, regardless of importance, appear in non-interruptive system UI locations, such as in the notification drawer and as a badge on the launcher icon." It may show on the lock screen, subject to the user's settings: "Beginning with Android 5.0, notifications can appear on the lock screen." (both from "About notifications"). What the incoming-call screen covers while a locked phone rings is not documented on the pages read.
- No page read says that any notification category makes a heads-up show over a call. Categories bear on Do Not Disturb.
- On an unlocked phone, whether another app's heads-up shows while the dialer's own incoming-call alert is up is not documented.
- **Whether the alert shows over the incoming-call screen on Benjamin's phone is a test, not a finding**, locked and unlocked (S5-4 items 10 and 11).

#### 5c. Full-screen intents on Android 14 and later

**Documented**

- "If your app targets Android 10 (API level 29) or later, you must request the `USE_FULL_SCREEN_INTENT` permission in your app's manifest file for the system to launch the full-screen activity associated with the time-sensitive notification." Locked: "a full-screen activity appears, covering the lockscreen." Unlocked: "the notification appears in an expanded form that includes options for handling or dismissing the notification."
- Android 14, apps targeting it: "apps that are allowed to use this permission are limited to those that provide calling and alarms only. The Google Play Store revokes default `USE_FULL_SCREEN_INTENT` permissions for any apps that don't fit this profile." Check with `NotificationManager.canUseFullScreenIntent`; send the user to `ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT`.
- source.android.com, full-screen intent limits: "For all apps being installed on Android 14, the USE_FULL_SCREEN_INTENT permission is enabled by default." Then: "Upon installation, the Google Play Store revokes the full-screen intent (FSI) permission" for apps without calling or alarm features. Its table, "Denied by user": unlocked, "HUN with pill buttons for 60s"; locked, "HUN with pill buttons shows up first in the list for 60s".

**Inferred**

- The SPEC asks for a notification, not a full-screen intent. CallReady is neither a calling nor an alarm app, so a published build would not have the permission by default.
- A debug build installed over adb is not installed by Play. By the "enabled by default" sentence it would likely have the permission, which a published build would not. Behaviour seen with it would not carry over.
- Whether a full-screen intent would show over the dialer's own incoming-call screen is not documented.

#### 5d. What Android 15, 16 and 17 changed for notifications posted from the background

- Android 15: the cooldown above. Android 16: "Notifications are now auto-grouped on the app's behalf." Android 17 Beta 1 release notes: "Strict size limits enforced on custom notification views to reduce memory usage."
- No page read (the behaviour-change pages for 15, 16 and 17, for targeting apps and for all apps, and the Android 17 release notes) restricts posting a standard notification from a background process. What limits CallReady is execution time after the unbind (finding 2), not permission to post.

### 6. The end of a call, and the 10-minute follow-up

**Documented**

- `TelephonyCallback.CallStateListener.onCallStateChanged`: "Requires `Manifest.permission.READ_PHONE_STATE`".
- `TelephonyManager.ACTION_PHONE_STATE_CHANGED`: "Requires `Manifest.permission.READ_PHONE_STATE`". On the number, the same entry: "If a receiving app has `Manifest.permission.READ_CALL_LOG` permission, a second extra `EXTRA_INCOMING_NUMBER` provides the phone number for incoming and outgoing calls as a String."
- The implicit broadcast exceptions page lists `ACTION_PHONE_STATE_CHANGED` under "Apps can continue to register listeners for the following broadcasts, no matter what API level the apps target.", with the reason "OEM telephony apps might need to receive these broadcasts."
- `TelecomManager.isInCall()`: "Requires `Manifest.permission.READ_PHONE_STATE`".
- `READ_PHONE_STATE` is "Protection level: dangerous".
- `AudioManager.getMode()`: "Returns the current audio mode." `MODE_IN_CALL`: "In call audio mode. A telephony call is established." The page shows no permission for `getMode()` or `addOnModeChangedListener()`.

**Inferred: detecting the end**

- The `CallScreeningService` gets no event when a call ends; the reference lists none, and Telecom has unbound it by then.
- An event at the end of a call needs `READ_PHONE_STATE`, a dangerous runtime permission.
- `AudioManager` needs no permission, by the page, but listening for a whole call needs a process kept alive for minutes (finding 2). It is usable as a one-off check when the follow-up fires: if the mode is still `MODE_IN_CALL`, wait. Whether `getMode()` reports a cellular call to a third-party app is not documented. Test.

**Documented: scheduling the follow-up**

- Exact alarms: "If your app targets Android 12 or higher, you must declare one of the "Alarms & reminders" permissions. Otherwise, a `SecurityException` occurs."
  - `SCHEDULE_EXACT_ALARM` is "Granted by the user". Android 14, all apps: it is "no longer being pre-granted to most newly installed apps targeting Android 13 and higher---the permission is denied by default." The reference calls it "a special access permission that can be revoked by the system or the user."
  - `USE_EXACT_ALARM` is "Granted automatically" and "Cannot be revoked by the user", but Play limits it to apps that are "an alarm or timer app" or "a calendar app that shows event notifications" (finding 9).
- Inexact alarms, `set()` and `setAndAllowWhileIdle()`: "On Android 12 (API level 31) and higher, the system invokes the alarm within one hour of the supplied trigger time, unless any battery-saving restrictions are in effect such as battery saver or Doze." `setWindow()`: "`windowLengthMillis` parameter values under `600000` are typically clipped to `600000`."
- WorkManager: `setInitialDelay(10, TimeUnit.MINUTES)` runs work "at least 10 minutes after it has been enqueued", and "The exact time that the worker is going to be executed also depends on the constraints that are used in your work request and on system optimizations."
- Android 16, all apps: "we're adjusting regular and expedited job execution runtime quota" by standby bucket and app state; "This change impacts tasks scheduled using WorkManager, JobScheduler, and DownloadManager."
- Android 15, all apps: entering the stopped state (force stop) cancels "all pending intents", alarms included.
- App hibernation, for apps targeting Android 12 or later on Android 12 or later: "Your app can't run jobs or alerts from the background."
- `USE_EXACT_ALARM` reference: "Keep in mind that this is a powerful permission and app stores may enforce policies to audit and review the use of this permission. Such audits may involve removal from the app store if the app is found to be misusing this permission."

**Inferred: the follow-up**

- WorkManager with a 10-minute initial delay, or an inexact alarm, needs no permission. It fires at 10 minutes or later, possibly much later under Doze or battery saver.
- Two exact-alarm routes give close to 10 minutes. Each has a cost, and this note chooses neither:
  - `SCHEDULE_EXACT_ALARM`. The cost is a special-access prompt the user must accept in Settings; it is denied by default for a new install, and the user or the system can revoke it later.
  - `USE_EXACT_ALARM`. Granted automatically and not revocable by the user. The cost is Play policy: Play allows it only for alarm, timer and calendar apps (finding 9), so Play would refuse the app if it were ever published with it. The app is not being published now.
- The SPEC's "10 minutes after the alert" is therefore "at least 10 minutes after" unless Benjamin rules for one of the two exact-alarm routes.

### 7. Android 15, 16 and 17: the service, background starts and the alert's tap

**Documented**

- No page read mentions `CallScreeningService`, call screening or Telecom among the changes for 15, 16 or 17. The pages read: behaviour changes for apps targeting each version and for all apps, and the Android 17 release notes.
- Tapping the alert is allowed: the background-start exceptions include "The activity is started from a `PendingIntent` that was sent by the system (for example, from a notification tap)."
- Trampolines are not (Android 12): "apps that target Android 12 or higher can't start activities from services or broadcast receivers that are used as notification trampolines." Use `PendingIntent.getActivity` for the tap.
- Android 12: "If your app targets Android 12, you must specify the mutability of each `PendingIntent` object that your app creates."
- The opt-ins, from the background-start page. Android 14, for the app that sends a `PendingIntent`: "When your app targets Android 14 (API level 34) or higher, it no longer grants its BAL privileges by default when sending a `PendingIntent`." Android 15, for the app that creates one: "When your app targets Android 15 (API level 35) or higher, an app that **creates** a `PendingIntent` no longer grants its background launch privileges by default." Android 17: "Starting with Android 17 (API 37+) using `IntentSender.sendIntent()` requires a sender-side opt-in." The Android 17 behaviour-change page adds: "Developers must migrate away from the legacy `MODE_BACKGROUND_ACTIVITY_START_ALLOWED` constant."
- On the lock screen: "If a notification action causes an app to launch an activity or send a direct reply, users must unlock the device before the app can invoke that notification action."
- Starting an activity from the service itself: the `CallScreeningService` reference says a caller-ID app "should launch an activity to show the caller ID information from `onScreenCall(Call.Details)`". The background-start exceptions page does not list `CallScreeningService`; it lists "The app has the `SYSTEM_ALERT_WINDOW` permission granted by the user." Android 15 adds: "Block non-visible windows from being considered for background activity launches."
- The page on starting foreground services from the background: "Apps that target Android 12 (API level 31) or higher can't start foreground services while the app is running in the background, except for a few special cases." Its list opens: "In the following situations, your app can start foreground services even while your app runs in the background:". None of its fourteen entries names a service of the app being bound by the system or by another app. Four might bear on CallReady, and none says that it does. One begins "Your app can start an activity from the background"; whether CallReady can is itself not established (the Inferred lines below). The other three:
  - "Apps with certain system roles or permission, such as device owners and profile owners."
  - "The user turns off battery optimizations for your app."
  - "Your app holds the `SYSTEM_ALERT_WINDOW` permission. Note: If your app targets Android 15 or higher, it must have the `SYSTEM_ALERT_WINDOW` permission *and* the app must currently have a visible overlay window."
- The page does not define "in the background" in the text read; it links elsewhere for that. The only definition this note quotes is Android 8's, in finding 2, option 1; that the page's link leads to it is not claimed.
- Android 14, apps targeting it: "If your app targets Android 14 (API level 34) or higher, it must specify at least one foreground service type for each foreground service within your app."

**Inferred**

- The alert's tap: CallReady creates the `PendingIntent`, and the system sends it when the user taps. So the sender opt-ins of Android 14 and 17 are not CallReady's to make. The creator opt-in of Android 15 is CallReady's; whether the tap needs it is not stated. Because the page lists a system-sent notification tap as allowed, it is inferred not to be needed. Test (S5-4 item 11).
- On a locked, ringing phone the tap waits for an unlock.
- Whether a role holder can start an activity straight from `onScreenCall` on Android 16 or 17 is not established. The SPEC does not ask for it.
- Whether a foreground service could keep the process active here is not established. Starting one turns on the same open question as finding 2, option 1 (whether CallReady counts as in the background while Telecom is bound), and on whether any of the four entries above applies. It would also need a declared foreground service type, and which type would fit was not researched. Test, beside option 1 (S5-4 item 7).

### 8. Simulating calls for S5-4

**Documented**

- Emulator console: "`gsm {call| accept| cancel| busy} phonenumber`"; "**call**: Simulates an inbound phone call from phonenumber."; "**cancel**: Terminates an inbound phone call from or outbound phone call to phonenumber."
- "The Android system handles simulated calls exactly as it would actual calls. The emulator doesn't support call audio."
- Without a console session: `adb emu command commandParameter`. With several emulators: `adb -s emulator-serial emu command commandParameter`. gRPC `EmulatorController/sendPhone` is the equivalent of `gsm call`.
- Extended controls, Phone: "Select or type a phone number in the **From** field.", then "**Call Device**", "**Hold Call**", "**End Call**".
- All runtime permissions at install: `adb shell install -g PATH_TO_APK_FILE`. Reset a denial: `adb shell pm clear-permission-flags PACKAGE_NAME PERMISSION_NAME user-set user-fixed`.

**Not documented**

- Any way to give a simulated call a withheld, restricted, unknown or payphone presentation, or a verification status.
- The number formats `gsm call` accepts. The page's SMS example uses a ten-digit number; whether a leading `+` is accepted is not stated.
- Granting the call-screening role from adb, on any page read.

**Inferred: what cannot be simulated**

- A withheld call, so finding 4 is settled only on the phone.
- Call audio, Wi-Fi calling and the carrier's behaviour.
- The dialer, lock screen and notification UI of Benjamin's Android 16 phone, which the phone maker may change. The emulator runs Google's images.

Example commands with the synthetic numbers: `adb emu gsm call 0491570156`, then `adb emu gsm cancel 0491570156`; and `adb emu gsm call 0491570006` for a number CallReady does not know.

### 9. Google Play policy, as it bears on the manifest

The app is not being published now. On the pages read (none dated):

- **SMS and Call Log permissions** restrict `READ_SMS`, `RECEIVE_MMS`, `RECEIVE_SMS`, `RECEIVE_WAP_PUSH`, `SEND_SMS`, `WRITE_SMS`, `READ_CALL_LOG`, `WRITE_CALL_LOG` and `PROCESS_OUTGOING_CALLS`. CallReady needs none of them. The page does not mention `READ_PHONE_STATE`, `READ_CONTACTS` or `POST_NOTIFICATIONS`. It lists "Caller ID, spam detection, and/or spam blocking" as an exception use case for those permissions.
- **Full-screen intents**: "only apps whose core functionality is a high-priority use case of setting an alarm or receiving phone or video calls will be automatically granted the USE_FULL_SCREEN_INTENT permission." Others need the user's grant.
- **Exact alarms**: `USE_EXACT_ALARM` only for "an alarm or timer app" or "a calendar app that shows event notifications". `SCHEDULE_EXACT_ALARM` "provides the same functionality but access must be granted by the user."
- **Contacts**: "Broad access to users' contacts is now restricted.", effective January 27, 2027; apps that do not need broad access "must use the more secure Android Contact Picker". Whether reading contacts only so that Telecom screens contacts' calls counts as broad access is not established.
- `BIND_SCREENING_SERVICE` on the service is a requirement of the platform, not a permission the app requests.

## What later tickets carry

**S5-2 (role request flow, explanation screen, notification permission)**

1. Check `isRoleAvailable(ROLE_CALL_SCREENING)` before offering the request.
2. The explanation screen prepares the user for the system dialog. By source (PermissionController's strings on `main`, which a phone maker may change), the dialog says "default caller ID & spam app" and "No permissions needed"; S5-4 item 1 checks the wording on the phone. The screen also says that taking the role moves it from whichever app holds it now (source: the role is exclusive), and that it may turn off the dialer's own screening (inferred; Test) (finding 3).
3. The request returns `RESULT_OK` or `RESULT_CANCELED` (documented). `RESULT_CANCELED` cannot tell apart a refusal in the dialog, a dismissal, a request that ended with no dialog because the user had ticked "Don’t ask again" earlier, and a request that ended with no dialog because the app does not qualify; that the last two return `RESULT_CANCELED` is inferred (finding 3). So after `RESULT_CANCELED`, check `isRoleHeld` and offer the way to Settings, rather than counting on another request showing the dialog.
4. After the role: check `areNotificationsEnabled()` before prompting for `POST_NOTIFICATIONS` (API 33 and later only). Prompt in context. Two denials end the prompts for good.
5. Check `isRoleHeld` and `areNotificationsEnabled()` on every app open. Show plainly when either is missing.
6. Whether to offer `READ_CONTACTS`, optional and explained (SPEC section 8), is Benjamin's to rule. [8 December 2026: ruled. The app does not ask for it (ruling 1).] It matters only for recruiters also saved in the phone's address book, and only on Android 11 and later.

**S5-3 (the service)**

1. Manifest: the `<service>` with `android:permission="android.permission.BIND_SCREENING_SERVICE"` and the `android.telecom.CallScreeningService` intent filter. `<uses-permission>` for `POST_NOTIFICATIONS`. No `READ_CONTACTS`, `READ_PHONE_STATE`, `USE_FULL_SCREEN_INTENT` or exact-alarm permission unless Benjamin rules for one.
2. In `onScreenCall` (main thread): post no alert unless `callDetails.callDirection == Call.Details.DIRECTION_INCOMING`. For an outgoing call `respondToCall` is documented as ignored; whether answering it matters is not documented, and answering is harmless by that sentence. For incoming calls, answer with every flag false. The "Screen calls" guide's sample builds its response with `.setDisallowCall(false)`, `.setRejectCall(false)`, `.setSilenceCall(false)`, `.setSkipCallLog(false)` and `.setSkipNotification(false)`, then calls `respondToCall(callDetails, response)`. The builder's reference does not state the defaults, so setting each one explicitly follows the sample. Nothing slow runs before the answer.
3. Keep the process active until `notify()` has returned, by a mechanism Benjamin approves from finding 2. Whatever the mechanism, the work must not be cancelled when the service is destroyed: at unbind if the service has not been started, or when it is stopped if it has.
4. Pass `callDetails.handle?.schemeSpecificPart` (or the URI's string; the normaliser takes either) to `CallerMatcher.match`. A null handle means withheld.
5. One alert channel created with `IMPORTANCE_HIGH`, at app start. A deliberate lock-screen visibility for the alert, because it names the employer and role (SPEC section 8).
6. Tap: `PendingIntent.getActivity` with `FLAG_IMMUTABLE`. No trampoline.
7. Never log the number (the matcher's rule), including in timing logs added for S5-4.
8. The time budget. Stage 1's note (`docs/decisions/2026-11-29-stage1-library-versions.md`) gives two mitigations: "Warm `PhoneNumberUtil.getInstance()` in the background at app start." (gotcha 14), and, if libphonenumber's first call is slow, "consider the asset-based `MetadataLoader` from the libphonenumber FAQ." ("Still to test on the real phone").

**S5-4 (emulator, then the phone)**

Emulator first, then the phone over wireless debugging. On the emulator, and in everything written down (notes, logs, test code, commits), use only the synthetic numbers. The phone steps need real calls, items 8 and 9 above all: a real number then lives only on the phone and in the local instance, and is never logged, noted or committed. Log outcomes and timings, never numbers.

1. The role request on a fresh install: the dialog's text; result codes; deny once, then twice with "Don’t ask again".
2. `POST_NOTIFICATIONS` after the role is granted, by `adb shell dumpsys package au.com.callready`. Also after a "Don't allow" given before the role.
3. SPEC section 6's rows on the emulator, with the demo set loaded (`demo-data/README.md`, "Demo calls to try"), none of these numbers being in the emulator's Contacts app:
   - `adb emu gsm call 0491570156`, a contact saved in CallReady: the saved-contact alert.
   - `adb emu gsm call 0491570006`, a number CallReady does not know: "Possible recruiter" with the live count.
   - A withheld number: cannot be simulated (item 8).
   - No live applications: with no live application in the cache (for example the demo set cleared on an emulator holding nothing else), a call from 0491 570 006 gives no alert.
4. 0491 570 156 saved in the emulator's Contacts app as well: no call to the service without `READ_CONTACTS`; then with it granted.
5. Time from `onScreenCall` to `notify()` returning, cold and warm. On the phone too.
6. Whether the process is frozen or killed after the unbind. A debug-only delay of 15 seconds before `notify()`, with and without the chosen keep-alive.
7. If the keep-alive is a started service or a foreground service: whether `startService` or `startForegroundService` from `onScreenCall` is allowed, before and after `respondToCall`.
8. On the phone only: a real withheld call from a second phone with caller ID hidden. Whether the service runs at all, and if so what `getHandle()` and `getHandlePresentation()` hold.
9. On the phone: the format of a real unknown caller's number reaching the matcher (record the format, not the number).
10. On the phone, unlocked: does the alert show as a heads-up while the incoming-call alert is up?
11. On the phone, locked: what is visible while it rings, and what a tap does.
12. Whether CallReady holding the role changes the phone dialer's spam or caller-ID behaviour. Which app held the role before.
13. With Do Not Disturb on, and with battery saver on: the alert, and the follow-up's delay.
14. After a phone restart, before the first unlock: whether any alert shows.
15. Wording to settle before the run: the backlog's "in flight mode" and SPEC section 9's "with mobile data and Wi-Fi off" are different conditions, and with Wi-Fi off the run cannot be watched over adb (Points for the SPEC and the backlog, item 5).

**S5-5 ("Not a job call")**

1. A notification action through `PendingIntent.getBroadcast` to a receiver that cancels the alert and records nothing. It starts no activity (trampoline rule).
2. Nothing on the call path touches the network. `security-reviewer` confirms it.

**S6-3 (prep card screen, notification deep link)**

1. The alert's content intent is an explicit `PendingIntent.getActivity`, `FLAG_IMMUTABLE`, carrying the application's ID. Its target is the compact prep card when one is cached. C-12 leaves the target open otherwise: "A non-live application has no cached card, and neither has a live one whose card is not generated yet. S5-3 and S6-3 decide what the alert's tap opens then" (C-12, "The cache").
2. One alert's intent must not stand in for another's. The "Create a notification" page, on reply actions: "You must provide a request code that is different for each conversation or provide an intent that doesn't return `true` when you call `equals()` on the reply intent of any other conversation. The conversation ID is frequently passed as part of the intent's extras bundle, but is ignored when you call `equals()`." That the same holds for content intents that differ only in the application ID they carry is inferred from that last sentence.
3. From the lock screen the tap waits for an unlock. Opening the card while the phone rings is checked in S5-4 item 11.

**S6-4 (after-call form)**

1. If the follow-up opens the after-call form, it fires "at least 10 minutes" after the alert (finding 6), unless Benjamin rules for one of the two exact-alarm routes: `SCHEDULE_EXACT_ALARM`, with its Settings prompt, or `USE_EXACT_ALARM`, outside Play policy. It can check `AudioManager.getMode()` and wait if a call is still on, once S5-4 shows that works.
2. Hibernation stops jobs and alarms, and a force stop on Android 15 and later cancels pending intents (both quoted in finding 6).

## Benjamin's rulings (8 December 2026)

Benjamin ruled on three of this note's points by dialog on 8 December 2026. Each question gave the options with their costs and a recommendation, and he chose the recommended option each time. The findings and the points below are kept as they were written before he ruled.

1. **The app does not ask for `READ_CONTACTS`** (point 3 below; S5-2 item 6). What was put to him: without the permission, a call from someone saved in the phone's own address book never reaches the app, so a recruiter saved there gets no alert; with it, every call from a personal contact would reach the app and, not being in CallReady, would show "Possible recruiter" while applications are live. He chose to keep recruiters in CallReady only. The app reads no contact list, as SPEC section 8 says.
2. **The follow-up notification comes at least 10 minutes after the alert** (point 4 below; finding 6). Neither exact-alarm permission is used. SPEC section 6 now says "at least 10 minutes after the alert".
3. **S5-4's test on the real phone is run with mobile data and Wi-Fi off, not in flight mode** (point 5 below). That is SPEC section 9's wording, and the backlog's S5-4 line now says the same. Wi-Fi is off during the run, so it cannot be watched over wireless debugging; the logs are read afterwards.

Still his to rule, each after a test on the phone:

- **Withheld calls** (point 1 below): what to do if S5-4 shows that a withheld call never reaches the service.
- **How the service stays active after it answers "allow"** (finding 2), and whether any candidate may start before the answer, which touches the hard rule "It always responds "allow" first, then notifies."

## Points for the SPEC and the backlog (for Benjamin; this note changes nothing)

[8 December 2026: points 3, 4 and 5 were ruled the same day. See "Benjamin's rulings" above. Point 1 is still open.]

1. **SPEC section 6, row 3 of the table (withheld number).** If S5-4 item 8 shows the service is never bound for a withheld call, the row cannot be met by the screening service. Options, none chosen:
   - Mark the row as not possible on Android. That also changes SPEC section 9 item 2 ("A call from an unknown or withheld number shows the live-applications alert."), the backlog's S5-4 line ("with a saved, an unknown and a withheld number"), and the demo calls table in `demo-data/README.md` ("Withheld number", "Same as unknown"). It bears on section 9's "CR-03 is never cut."
   - Add `READ_PHONE_STATE` and a manifest receiver for `ACTION_PHONE_STATE_CHANGED` to learn that a call is ringing. The broadcast gives no number, so the app could only alert when the screening service was not called for that call. By finding 1 the service is also not called for anyone saved in the phone's address book while `READ_CONTACTS` is not held, and never for them on Android 10. So, without `READ_CONTACTS`, this receiver would show the generic "Possible recruiter" alert for every personal contact who rings while applications are live, and a recruiter who is also in the address book would get the generic alert in place of their own. How this option behaves therefore depends on the `READ_CONTACTS` ruling (S5-2 item 6); on Android 10 it cannot tell those calls from withheld ones at all. It changes section 8 and needs its own test.
2. **SPEC section 6, the verification paragraph,** is answered here, except the items marked Test.
3. **`READ_CONTACTS`.** The finding: it is needed only for recruiters who are also saved in the phone's address book, and only on Android 11 and later (finding 1). How that reads against SPEC section 8, and whether to offer the permission, are Benjamin's (S5-2 item 6).
4. **SPEC section 6, "10 minutes after the alert",** means "at least 10 minutes" unless one of the two exact-alarm routes in finding 6 is chosen.
5. **S5-4 wording: SPEC section 9 and the backlog.** The backlog says "the real phone in flight mode"; SPEC section 9 says "with mobile data and Wi-Fi off". Flight mode usually turns the cellular radio off, and then no ordinary call arrives. That is inferred; no official page read states it. One of the two wordings is meant. SPEC section 9's wording has Wi-Fi off, and wireless debugging needs the phone and the computer on the same wireless network (C-22, E5). So a run with Wi-Fi off cannot be watched over adb: logs are kept on the phone and read once Wi-Fi is back.

## Not established

1. **Withheld calls.** Whether the service is bound for a withheld, unknown, unavailable or payphone presentation on Benjamin's phone. Documentation and AOSP source disagree.
2. **Versions not read.** The contacts rule at the Android 12 to 15 and 17 tags.
3. **Work after the answer.** Whether it finishes on the phone. Whether CallReady counts as foreground while Telecom is bound, so that it may start a service then. Whether a foreground service can be started from `onScreenCall`, and under which type. The phone's freezer timing.
4. **The role and the notification permission.** Whether a role grant overrides an earlier "Don't allow" (`overrideUserWhenGranting` not traced). Whether losing the role revokes `POST_NOTIFICATIONS`.
5. **The role and the phone.** Whether the `SYSTEM_ALERT_WINDOW` app-op from the role needs that permission in the manifest to take effect. Whether hibernation removes a role. Which app holds the role on Benjamin's phone now, and whether his dialer's spam screening depends on it.
6. **The alert's visibility.** Whether a heads-up shows over the dialer's incoming-call alert, unlocked. What the incoming-call screen covers, and what shows, on a locked phone while it rings. Whether any notification category matters.
7. **Full-screen intents.** Whether a full-screen intent would show over the dialer's own incoming-call screen.
8. **`AudioManager`.** Whether `getMode()` reports a cellular call to a third-party app with no permission.
9. **Emulator inputs.** Number formats `gsm call` accepts. Any way to simulate a withheld presentation.
10. **Edge states.** Behaviour before the first unlock after a restart. Behaviour after a force stop: whether Telecom binds a stopped package's service.
11. **Policy.** Whether Play's 2027 contacts policy would count `READ_CONTACTS` held only for screening as broad access.
12. **Flight mode.** That flight mode stops ordinary calls on Benjamin's phone (inferred, not read).
13. **Granting the role over adb.** No page read documents a way to grant the call-screening role from adb.
14. **Outgoing calls.** Whether the service must still answer an outgoing call's screening. The reference says only that `respondToCall` is ignored for calls that are not incoming.
15. **The alert's tap.** Whether the tap needs CallReady's creator opt-in of Android 15 (inferred not, finding 7).

## Sources

Every source was read on 8 December 2026. The developer.android.com, source.android.com and support.google.com pages showed no date in the form fetched.

Android developer documentation:

- `CallScreeningService` reference: https://developer.android.com/reference/android/telecom/CallScreeningService
- `CallScreeningService.CallResponse.Builder` reference: https://developer.android.com/reference/android/telecom/CallScreeningService.CallResponse.Builder
- Screen calls (guide): https://developer.android.com/develop/connectivity/telecom/dialer-app/screen-calls
- `Call.Details` reference: https://developer.android.com/reference/android/telecom/Call.Details
- `TelecomManager` reference (presentation values, `isInCall`): https://developer.android.com/reference/android/telecom/TelecomManager
- `RoleManager` reference: https://developer.android.com/reference/android/app/role/RoleManager
- `Manifest.permission` reference (protection levels): https://developer.android.com/reference/android/Manifest.permission
- `Uri` reference: https://developer.android.com/reference/android/net/Uri
- `TelephonyCallback.CallStateListener` reference: https://developer.android.com/reference/android/telephony/TelephonyCallback.CallStateListener
- `TelephonyManager` reference (`ACTION_PHONE_STATE_CHANGED`, `getCallState`): https://developer.android.com/reference/android/telephony/TelephonyManager
- `AudioManager` reference: https://developer.android.com/reference/android/media/AudioManager
- Android 11 features ("CallScreeningService updates"): https://developer.android.com/about/versions/11/features
- Android 12 behaviour changes, targeting (trampolines, mutability, exact alarms): https://developer.android.com/about/versions/12/behavior-changes-12
- Android 14 behaviour changes, all apps (exact alarms, cached-app enforcement): https://developer.android.com/about/versions/14/behavior-changes-all
- Android 14 behaviour changes, targeting (full-screen intents, background starts): https://developer.android.com/about/versions/14/behavior-changes-14
- Android 15 behaviour changes, targeting: https://developer.android.com/about/versions/15/behavior-changes-15
- Android 15 behaviour changes, all apps: https://developer.android.com/about/versions/15/behavior-changes-all
- Android 16 behaviour changes, targeting: https://developer.android.com/about/versions/16/behavior-changes-16
- Android 16 behaviour changes, all apps (JobScheduler quotas): https://developer.android.com/about/versions/16/behavior-changes-all
- Android 17 behaviour changes, targeting: https://developer.android.com/about/versions/17/behavior-changes-17
- Android 17 behaviour changes, all apps: https://developer.android.com/about/versions/17/behavior-changes-all
- Android 17 release notes (Beta 1 to Beta 4.1, February to June 2026): https://developer.android.com/about/versions/17/release-notes
- Android 8 background execution limits: https://developer.android.com/about/versions/oreo/background
- Bound services: https://developer.android.com/develop/background-work/services/bound-services
- Processes and app lifecycle: https://developer.android.com/guide/components/activities/process-lifecycle
- Background activity starts: https://developer.android.com/guide/components/activities/background-starts
- Foreground service background-start restrictions: https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start
- Implicit broadcast exceptions: https://developer.android.com/develop/background-work/background-tasks/broadcasts/broadcast-exceptions
- App hibernation: https://developer.android.com/topic/performance/app-hibernation
- Notification runtime permission: https://developer.android.com/develop/ui/views/notifications/notification-permission
- About notifications (heads-up, importance, Android 15 and 16 behaviour): https://developer.android.com/develop/ui/compose/notifications
- Notification channels: https://developer.android.com/develop/ui/compose/notifications/channels
- Create a notification (tap action, full-screen intent, lock screen): https://developer.android.com/develop/ui/compose/notifications/create-notification
- Request runtime permissions: https://developer.android.com/training/permissions/requesting
- Schedule alarms: https://developer.android.com/develop/background-work/services/alarms
- Define work requests (delayed and expedited work): https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work
- Emulator console: https://developer.android.com/studio/run/emulator-console
- Emulator extended controls: https://developer.android.com/studio/run/emulator-extended-controls

source.android.com:

- Cached apps freezer: https://source.android.com/docs/core/perf/cached-apps-freezer
- Full-screen intent limits: https://source.android.com/docs/core/permissions/fsi-limits

AOSP source (android.googlesource.com; "(source)" in the findings):

- Telecom `CallScreeningServiceFilter.java`, `main` and `android-16.0.0_r1` (blob efac87d1): https://android.googlesource.com/platform/packages/services/Telecomm/+/refs/heads/main/src/com/android/server/telecom/callfiltering/CallScreeningServiceFilter.java
- The same file at `android-11.0.0_r1` (blob 1e52c5a9): https://android.googlesource.com/platform/packages/services/Telecomm/+/refs/tags/android-11.0.0_r1/src/com/android/server/telecom/callfiltering/CallScreeningServiceFilter.java
- Telecom `CallScreeningServiceController.java`, `android-10.0.0_r1` (blob 5b1971e5): https://android.googlesource.com/platform/packages/services/Telecomm/+/refs/tags/android-10.0.0_r1/src/com/android/server/telecom/callfiltering/CallScreeningServiceController.java
- Telecom `IncomingCallFilterGraph.java`, `main` (blob a606a4d2): https://android.googlesource.com/platform/packages/services/Telecomm/+/refs/heads/main/src/com/android/server/telecom/callfiltering/IncomingCallFilterGraph.java
- Telecom `Timeouts.java`, `main` (blob ee182500): https://android.googlesource.com/platform/packages/services/Telecomm/+/refs/heads/main/src/com/android/server/telecom/Timeouts.java
- Telecom `CallScreeningServiceHelper.java`, `main` (blob fa436d4c): https://android.googlesource.com/platform/packages/services/Telecomm/+/refs/heads/main/src/com/android/server/telecom/CallScreeningServiceHelper.java
- Telecom `CallsManager.java`, `main` (blob 22b28b5d; first part only): https://android.googlesource.com/platform/packages/services/Telecomm/+/refs/heads/main/src/com/android/server/telecom/CallsManager.java
- Telecom `ParcelableCallUtils.java`, `android-16.0.0_r1` (blob 5764a9c1) and `main`: https://android.googlesource.com/platform/packages/services/Telecomm/+/refs/tags/android-16.0.0_r1/src/com/android/server/telecom/ParcelableCallUtils.java
- Framework `CallScreeningService.java`, `main` (blob d1d16ff8): https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/telecomm/java/android/telecom/CallScreeningService.java
- PermissionController `roles.xml`, `android-16.0.0_r1` (blob 78017c32), `android-13.0.0_r1` (blob 2c86711c), `main` (blob 3d858a9c): https://android.googlesource.com/platform/packages/modules/Permission/+/refs/tags/android-16.0.0_r1/PermissionController/res/xml/roles.xml
- PermissionController `strings.xml`, `main` (blob 82c7889c): https://android.googlesource.com/platform/packages/modules/Permission/+/refs/heads/main/PermissionController/res/values/strings.xml
- PermissionController `RequestRoleFragment.java`, `main` (blob 97ed74c0): https://android.googlesource.com/platform/packages/modules/Permission/+/refs/heads/main/PermissionController/src/com/android/permissioncontroller/role/ui/RequestRoleFragment.java
- PermissionController `RequestRoleActivity.java`, `main` (blob 0c3ea341): https://android.googlesource.com/platform/packages/modules/Permission/+/refs/heads/main/PermissionController/src/com/android/permissioncontroller/role/ui/RequestRoleActivity.java

Google Play policy (support.google.com):

- Use of SMS or Call Log permission groups: https://support.google.com/googleplay/android-developer/answer/10208820
- Full-screen intent permission: https://support.google.com/googleplay/android-developer/answer/13392821
- Permissions and APIs that access sensitive information (exact alarms, contacts, full-screen intents): https://support.google.com/googleplay/android-developer/answer/13986130
- Policy deadlines (contacts permissions policy, announced 15 April 2026): https://support.google.com/googleplay/android-developer/answer/12253906

Repository files read for context: `docs/SPEC.md`, `docs/BACKLOG.md`, the root `CLAUDE.md` (the hard rules), `demo-data/README.md`, `docs/decisions/2026-11-29-stage1-library-versions.md`, `docs/decisions/2026-11-30-C-12-phone-cache-and-outbox.md` ("The cache"), `docs/decisions/2026-12-05-C-21-proxy-and-container-findings.md`, `docs/decisions/2026-12-07-C-22-local-runbook-research.md`, `android/app/build.gradle.kts`, `android/app/src/main/AndroidManifest.xml`, and the matcher and normaliser under `android/app/src/main/java/au/com/callready/data/`.
