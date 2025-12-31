// Firebase Authentication utilities
import {
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut as firebaseSignOut,
  sendEmailVerification,
  onAuthStateChanged,
} from 'firebase/auth';
import type { User as FirebaseUser, UserCredential } from 'firebase/auth';
import { doc, setDoc, getDoc, serverTimestamp } from 'firebase/firestore';
import { getFirebaseAuth, getFirebaseFirestore, googleProvider } from './index';
import type { User } from '@shared/types';

// Sign up with email and password
export async function signUpWithEmail(
  email: string,
  password: string
): Promise<UserCredential> {
  const auth = getFirebaseAuth();
  const credential = await createUserWithEmailAndPassword(auth, email, password);

  // Send email verification
  await sendEmailVerification(credential.user);

  // Create user document in Firestore
  await createUserDocument(credential.user);

  return credential;
}

// Sign in with email and password
export async function signInWithEmail(
  email: string,
  password: string
): Promise<UserCredential> {
  const auth = getFirebaseAuth();
  return signInWithEmailAndPassword(auth, email, password);
}

// Sign in with Google OAuth
export async function signInWithGoogle(): Promise<UserCredential> {
  const auth = getFirebaseAuth();
  const credential = await signInWithPopup(auth, googleProvider);

  // Create user document if it doesn't exist
  await createUserDocument(credential.user);

  return credential;
}

// Sign out
export async function signOut(): Promise<void> {
  const auth = getFirebaseAuth();
  return firebaseSignOut(auth);
}

// Send email verification
export async function resendEmailVerification(): Promise<void> {
  const auth = getFirebaseAuth();
  const user = auth.currentUser;

  if (!user) {
    throw new Error('No user is currently signed in');
  }

  await sendEmailVerification(user);
}

// Create user document in Firestore
async function createUserDocument(firebaseUser: FirebaseUser): Promise<void> {
  const db = getFirebaseFirestore();
  const userRef = doc(db, 'users', firebaseUser.uid);

  // Check if user document already exists
  const userDoc = await getDoc(userRef);
  if (userDoc.exists()) {
    return;
  }

  // Create new user document
  const userData: Omit<User, 'createdAt'> & { createdAt: ReturnType<typeof serverTimestamp> } = {
    uid: firebaseUser.uid,
    email: firebaseUser.email || '',
    emailVerified: firebaseUser.emailVerified,
    createdAt: serverTimestamp(),
    pronunciationDictionary: {},
  };

  await setDoc(userRef, userData);
}

// Subscribe to auth state changes
export function subscribeToAuthState(
  callback: (user: FirebaseUser | null) => void
): () => void {
  const auth = getFirebaseAuth();
  return onAuthStateChanged(auth, callback);
}

// Get current user
export function getCurrentUser(): FirebaseUser | null {
  const auth = getFirebaseAuth();
  return auth.currentUser;
}

// Get ID token for API calls
export async function getIdToken(): Promise<string | null> {
  const auth = getFirebaseAuth();
  const user = auth.currentUser;

  if (!user) {
    return null;
  }

  return user.getIdToken();
}

// Refresh ID token
export async function refreshIdToken(): Promise<string | null> {
  const auth = getFirebaseAuth();
  const user = auth.currentUser;

  if (!user) {
    return null;
  }

  return user.getIdToken(true);
}
