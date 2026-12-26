// Who is signed in: a Firebase account, or a guest session when the server allows it.
const DEMO_KEY = "cs_demo_session";
const PLAN_KEY = "cs_plan_choice";

let loading;
// The example file has YOUR_ placeholders. The site then offers guest access only.
const configured = () => window.FIREBASE_CONFIG && !window.FIREBASE_CONFIG.apiKey.startsWith("YOUR_");

/** Firebase auth functions and instance, downloaded only when needed. Null when not configured. */
export function firebase() {
  if (!configured()) return Promise.resolve(null);
  loading ??= Promise.all([import("firebase/app"), import("firebase/auth")]).then(async ([app, fb]) => {
    const auth = fb.getAuth(app.initializeApp(window.FIREBASE_CONFIG));
    await auth.authStateReady();
    return { ...fb, auth };
  });
  return loading;
}

/** The restored Firebase user, or null. */
export const restoredUser = async () => (await firebase())?.auth.currentUser ?? null;

export const guestToken = () => sessionStorage.getItem(DEMO_KEY);
export const startGuest = (token) => sessionStorage.setItem(DEMO_KEY, token);
export const endGuest = () => sessionStorage.removeItem(DEMO_KEY);

export async function getToken() {
  return guestToken() || (await (await restoredUser())?.getIdToken()) || "";
}

export async function signOut() {
  if (guestToken()) return endGuest();
  const fb = await firebase();
  await fb?.signOut(fb.auth);
}

// A plan picked on the landing page, remembered through sign-up and email verification.
export const rememberPlan = (plan) => localStorage.setItem(PLAN_KEY, plan);
export function takePlan() {
  const plan = localStorage.getItem(PLAN_KEY);
  localStorage.removeItem(PLAN_KEY);
  return plan;
}
