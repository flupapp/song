import { setTimeout as delay } from 'node:timers/promises';
import { eq } from 'drizzle-orm';
import type { LibSQLDatabase } from 'drizzle-orm/libsql';
import * as schema from './db/schema';

export async function persistRecording(
	db: LibSQLDatabase<typeof schema>,
	songId: string,
	values: typeof schema.songs.$inferInsert,
	entries: (typeof schema.platformLinks.$inferInsert)[],
	aliases: (typeof schema.urlLookups.$inferInsert)[],
	replace: boolean
): Promise<void> {
	for (let attempt = 0; ; attempt++) {
		try {
			await writeRecording(db, songId, values, entries, aliases, replace);
			return;
		} catch (error) {
			if (!isBusy(error) || attempt === 7) throw error;
			await delay(10 * 2 ** attempt);
		}
	}
}

function isBusy(error: unknown): boolean {
	if (!(error instanceof Error)) return false;
	if ('code' in error && error.code === 'SQLITE_BUSY') return true;
	return isBusy(error.cause);
}

async function writeRecording(
	db: LibSQLDatabase<typeof schema>,
	songId: string,
	values: typeof schema.songs.$inferInsert,
	entries: (typeof schema.platformLinks.$inferInsert)[],
	aliases: (typeof schema.urlLookups.$inferInsert)[],
	replace: boolean
): Promise<void> {
	await db.transaction(async (tx) => {
		if (replace) {
			await tx.update(schema.songs).set(values).where(eq(schema.songs.id, songId));
			await tx.delete(schema.platformLinks).where(eq(schema.platformLinks.songId, songId));
			await tx.delete(schema.urlLookups).where(eq(schema.urlLookups.songId, songId));
		} else {
			const inserted = await tx
				.insert(schema.songs)
				.values(values)
				.onConflictDoNothing({ target: schema.songs.id })
				.returning({ id: schema.songs.id });
			if (!inserted.length) return;
		}
		await tx.insert(schema.platformLinks).values(entries);
		if (aliases.length) await tx.insert(schema.urlLookups).values(aliases).onConflictDoNothing();
	});
}
