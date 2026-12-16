# DevicePairing

Developer page for `apps/web/src/devices/DevicePairing.tsx` (93 lines at base `0ac4617a`). Pairing controls for each row of the admin device list: show pairing state, create a one-time code, revoke.

## Exports

- `PairingState` (line 7): `Record<deviceId, { paired, active_tokens, last_used_at }>`.
- `usePairingStatus(deviceCount, enabled)` (line 10): returns `{ state, refresh }`. One `GET /devices/pairing-status` for the whole list (line 14). It runs when `enabled` is true and again when `deviceCount` changes (lines 20-22). Any failure sets an empty state, so every device shows as not paired.
- `DevicePairingControls({ device, pairing, onChanged })` (line 28):
  - Badge: "revoked" if `device.status === "revoked"`, else paired or not paired from `pairing?.paired` (line 57).
  - "Pairing code" button (not for revoked devices): `POST /devices/{id}/pairing-code` (line 47). The reply `{ code, tenant_slug, expires_at }` is shown in an info banner with the "shown once" label, the workspace slug and the expiry time (lines 66-71). The code is held only in component state.
  - "Revoke" button opens a `ConfirmDialog`; on confirm it calls `POST /devices/{id}/revoke`, clears the shown code, then awaits `onChanged()` (lines 79-89). Errors from either call show in an error banner.

## Server side

`apps/api/app/device_pairing.py`: `create_pairing_code` (line 81, permission `device:write`; 409 for a revoked device; one live code per device, a new code replaces an unused older one), the revoke route (line 150), `pairing_status` (line 172, permission `device:read`). The phone app uses the code with `POST devices/pair` (see `docs/dev/android/DeviceApiClient.md`).

## Who uses it

`apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx` line 630 imports both exports. `usePairingStatus(devices.length, mode === "admin")` is called on line 664; `DevicePairingControls` is rendered per device on line 763 and its `onChanged` reloads devices and pairing state.

## Tests

No test imports this file. The revoke dialog wording is pinned in Arabic: `confirmRevokeDeviceMsg` must contain "فورًا" (`apps/web/src/i18n/arCopy.test.ts` line 69).
