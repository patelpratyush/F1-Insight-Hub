import { toNextJsHandler } from "better-auth/next-js";
import { auth } from "@/lib/auth";

const handler = toNextJsHandler(auth);

/** Without its database the sign-in library throws. Callers get an answer they can show instead of an empty error. */
const answering = (handle: (request: Request) => Promise<Response>) => async (request: Request) => {
  try {
    return await handle(request);
  } catch (e) {
    console.error("sign-in request failed:", e instanceof Error ? e.message : "unknown");
    return Response.json({ code: "ACCOUNTS_UNAVAILABLE", message: "Accounts can't be reached right now. Please try again later." }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
};

export const GET = answering(handler.GET);
export const POST = answering(handler.POST);
