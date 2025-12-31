// Firebase initialization and exports
import { initializeApp, getApps } from 'firebase/app';
import type { FirebaseApp } from 'firebase/app';
import {
  getAuth,
  GoogleAuthProvider,
  EmailAuthProvider,
} from 'firebase/auth';
import type { Auth } from 'firebase/auth';
import { getFirestore } from 'firebase/firestore';
import type { Firestore } from 'firebase/firestore';
import { firebaseConfig, validateFirebaseConfig } from './config';

let app: FirebaseApp | null = null;
let auth: Auth | null = null;
let db: Firestore | null = null;

// Initialize Firebase only once
export function initializeFirebase(): FirebaseApp {
  if (app) return app;

  if (!validateFirebaseConfig()) {
    console.warn(
      'Firebase configuration is incomplete. Please set environment variables.'
    );
  }

  // Check if Firebase is already initialized
  const existingApps = getApps();
  if (existingApps.length > 0) {
    app = existingApps[0];
  } else {
    app = initializeApp(firebaseConfig);
  }

  return app;
}

// Get Firebase Auth instance
export function getFirebaseAuth(): Auth {
  if (auth) return auth;

  const firebaseApp = initializeFirebase();
  auth = getAuth(firebaseApp);
  return auth;
}

// Get Firestore instance
export function getFirebaseFirestore(): Firestore {
  if (db) return db;

  const firebaseApp = initializeFirebase();
  db = getFirestore(firebaseApp);
  return db;
}

// Auth providers
export const googleProvider = new GoogleAuthProvider();
export const emailProvider = new EmailAuthProvider();

// Re-export types and utilities
export { firebaseConfig, validateFirebaseConfig } from './config';
export type { FirebaseApp } from 'firebase/app';
export type { Auth, User as FirebaseUser } from 'firebase/auth';
export type { Firestore } from 'firebase/firestore';
