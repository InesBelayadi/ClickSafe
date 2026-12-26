// Copy this file to firebase-config.js and fill in the values from:
// Firebase console > Project settings > Your apps > Web app.
//
// These values are public by design. Protect the project by restricting the API key to
// your domains (Google Cloud console > Credentials) and enabling only the sign-in methods
// you use. ClickSafe uses Firebase for login only, not Firestore, so keep Firestore rules closed.
window.FIREBASE_CONFIG = {
  apiKey: "YOUR_API_KEY",
  authDomain: "YOUR_PROJECT.firebaseapp.com",
  projectId: "YOUR_PROJECT",
  appId: "YOUR_APP_ID",
};
