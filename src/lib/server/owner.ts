import { and, eq } from 'drizzle-orm';
import type { LibSQLDatabase } from 'drizzle-orm/libsql';
import * as schema from './db/schema';

export function isAllowedOwner(email: string, allowedEmail: string | undefined): boolean {
	return !!allowedEmail && email === allowedEmail;
}

export async function resolveSpotifyOwner(
	db: LibSQLDatabase<typeof schema>,
	allowedEmail: string | undefined
): Promise<string | null> {
	if (!allowedEmail) return null;

	const matches = await db
		.select({ userId: schema.account.userId })
		.from(schema.account)
		.innerJoin(schema.user, eq(schema.account.userId, schema.user.id))
		.where(and(eq(schema.account.providerId, 'spotify'), eq(schema.user.email, allowedEmail)))
		.limit(2);
	return matches.length === 1 ? matches[0].userId : null;
}
