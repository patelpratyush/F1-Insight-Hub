/** For things that have no saved copy: they are private, change by the minute, or aren't ours to store. */
export function NeedsLiveService({ what, why }: { what: string; why: string }) {
  return (
    <div role="status" className="rounded-[14px] border-l-4 border-l-timing-yellow bg-carbon-800 p-6">
      <h2 className="condensed text-[26px] font-bold leading-tight">{what} can&apos;t be reached right now</h2>
      <p className="mt-1 max-w-2xl text-[17px] leading-relaxed text-carbon-200">{why} Nothing is lost: it comes back with the data service. Results, replays, the garage and the strategy simulator still work.</p>
    </div>
  );
}
