import { drizzle } from 'drizzle-orm/libsql';
import { createClient } from '@libsql/client';
import * as schema from './schema';
import { env } from '$env/dynamic/private';
import { databaseCredentials } from './config';

const client = createClient(databaseCredentials(env));

export const db = drizzle(client, { schema });
