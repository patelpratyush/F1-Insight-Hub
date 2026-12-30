import { useSyncExternalStore } from "react";

const never = () => () => {};

/** False in the server's HTML, true once the page's scripts are running and its forms are handled by them. */
export const useHydrated = () => useSyncExternalStore(never, () => true, () => false);
