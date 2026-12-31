/** The replay's cameras. Kept apart from the rig so the page can list them without loading three.js. */
export const CAMERAS = {
  chase: { name: "Chase", key: "1" },
  onboard: { name: "Onboard", key: "2" },
  trackside: { name: "Trackside", key: "3" },
  helicopter: { name: "Helicopter", key: "4" },
  top: { name: "Top down", key: "5" },
  orbit: { name: "Close orbit", key: "6" },
  free: { name: "Free", key: "7" },
} as const;
export type CameraMode = keyof typeof CAMERAS;
export const CAMERA_MODES = Object.keys(CAMERAS) as CameraMode[];
