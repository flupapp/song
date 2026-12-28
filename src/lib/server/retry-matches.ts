import { and, eq, isNull, lte, or } from 'drizzle-orm';
import type { LibSQLDatabase } from 'drizzle-orm/libsql';
import * as schema from './db/schema';
import type { PlatformProvider } from './platforms/types';

const RETRY_INTERVAL_MS = 6 * 60 * 60 * 1000;

export async function retryMissingMatches(
	db: LibSQLDatabase<typeof schema>,
	song: typeof schema.songs.$inferSelect,
	links: (typeof schema.platformLinks.$inferSelect)[],
	providers: PlatformProvider[],
	normalizeUrl: (url: string) => string,
	now = new Date()
): Promise<boolean> {
	const available = new Set(links.map((link) => link.platform));
	const missing = providers.filter((provider) => !available.has(provider.name));
	if (!missing.length) return false;

	const cutoff = new Date(now.getTime() - RETRY_INTERVAL_MS);
	if (song.updatedAt && song.updatedAt > cutoff) return false;
	const claimed = await db
		.update(schema.songs)
		.set({ updatedAt: now })
		.where(
			and(
				eq(schema.songs.id, song.id),
				or(isNull(schema.songs.updatedAt), lte(schema.songs.updatedAt, cutoff))
			)
		)
		.returning({ id: schema.songs.id });
	if (!claimed.length) return false;

	const results = await Promise.allSettled(
		missing.map((provider) => provider.search(song.title, song.artistName, song.type))
	);
	const entries: (typeof schema.platformLinks.$inferInsert)[] = [];
	for (const result of results) {
		if (result.status === 'rejected') {
			console.error('Platform search failed:', result.reason);
		} else if (result.value) {
			entries.push({ songId: song.id, platform: result.value.platform, url: result.value.url });
		}
	}
	if (!entries.length) return false;
	await db.transaction(async (tx) => {
		await tx.insert(schema.platformLinks).values(entries);
		await tx
			.insert(schema.urlLookups)
			.values(entries.map((entry) => ({ url: normalizeUrl(entry.url), songId: song.id })))
			.onConflictDoNothing();
	});
	return true;
}
