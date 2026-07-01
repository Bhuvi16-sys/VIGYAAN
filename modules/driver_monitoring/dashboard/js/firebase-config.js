// VIGYAAN Firebase SDK configuration configuration
const firebaseConfig = {
  apiKey: "AIzaSyA8LUmGJQmqQ68bfBCDiPQCaRNBeCSWjmw",
  authDomain: "vigyaan-89359.firebaseapp.com",
  projectId: "vigyaan-89359",
  storageBucket: "vigyaan-89359.firebasestorage.app",
  messagingSenderId: "343517210151",
  appId: "1:343517210151:web:d8399980f9552d8f045002"
};

// Initialize Firebase compat mode
if (typeof firebase !== 'undefined') {
  firebase.initializeApp(firebaseConfig);
  window.db = firebase.firestore();
  window.auth = firebase.auth();
} else {
  console.warn("Firebase not initialized: scripts not loaded.");
}
