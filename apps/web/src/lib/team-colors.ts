import { getApi, PUBLIC } from "./api";
import { NEUTRAL } from "./home";

/** Team colours live on /v1/teams/{ref}; one cached read per team (shortcut: move colour onto TeamRef if this grows). */
export async function teamColors(refs: string[]): Promise<Record<string, string>> {
  const unique = [...new Set(refs)];
  const pairs = await Promise.all(
    unique.map(async (ref) => {
      const { data } = await getApi()
        .GET("/v1/teams/{ref}", { params: { path: { ref } }, ...PUBLIC })
        .catch(() => ({ data: undefined }));
      return [ref, data?.color ?? NEUTRAL] as const;
    }),
  );
  return Object.fromEntries(pairs);
}
