interface DatabaseEnvironment {
	[key: string]: string | undefined;
	DATABASE_ENVIRONMENT?: string;
	DATABASE_URL?: string;
	DATABASE_AUTH_TOKEN?: string;
	PREVIEW_DATABASE_URL?: string;
	PREVIEW_DATABASE_AUTH_TOKEN?: string;
	VERCEL_ENV?: string;
}

export function databaseCredentials(env: DatabaseEnvironment): { url: string; authToken: string } {
	const environment = env.DATABASE_ENVIRONMENT;
	if (environment !== 'local' && environment !== 'preview' && environment !== 'production') {
		throw new Error('DATABASE_ENVIRONMENT must be local, preview, or production');
	}
	if (env.VERCEL_ENV && env.VERCEL_ENV !== environment) {
		throw new Error('DATABASE_ENVIRONMENT does not match VERCEL_ENV');
	}
	const url = environment === 'preview' ? env.PREVIEW_DATABASE_URL : env.DATABASE_URL;
	const authToken =
		environment === 'preview' ? env.PREVIEW_DATABASE_AUTH_TOKEN : env.DATABASE_AUTH_TOKEN;
	if (!url || !authToken) throw new Error(`Database credentials are missing for ${environment}`);
	return { url, authToken };
}
