import { useSession } from "@tanstack/react-start/server";

export interface AdminSessionData {
	userId: string;
	username: string;
	role: "admin" | "moderator";
	// The session token issued by the API at login. The client never mints its
	// own token; it only stores and forwards what the API gave it.
	sessionToken: string;
}

// Session secret - in production, use environment variable
const SESSION_SECRET =
	process.env.SESSION_SECRET || "chirp-admin-session-secret-key-at-least-32-chars";

export function getAdminSession() {
	// biome-ignore lint/correctness/useHookAtTopLevel: server-side session helper, not a React hook
	return useSession<AdminSessionData>({
		password: SESSION_SECRET,
		name: "chirp-admin-session",
		cookie: {
			httpOnly: true,
			secure: process.env.NODE_ENV === "production",
			sameSite: "lax",
			maxAge: 60 * 60 * 8, // 8 hours (shorter for admin)
		},
	});
}

export async function getAdminSessionData(): Promise<AdminSessionData | null> {
	const session = await getAdminSession();
	if (!session.data.userId || !session.data.role || !session.data.sessionToken) {
		return null;
	}
	// Verify role is admin or moderator
	if (session.data.role !== "admin" && session.data.role !== "moderator") {
		return null;
	}
	return session.data as AdminSessionData;
}

export async function setAdminSessionData(data: AdminSessionData): Promise<void> {
	const session = await getAdminSession();
	await session.update(data);
}

export async function clearAdminSessionData(): Promise<void> {
	const session = await getAdminSession();
	await session.clear();
}

export async function requireAdminAuth(): Promise<AdminSessionData> {
	const session = await getAdminSessionData();
	if (!session) {
		throw new Error("Admin access required");
	}
	return session;
}
