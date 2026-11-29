/*
 * config.js
 * ---------
 * Where the website finds the FastAPI backend.
 * On your laptop it uses the local backend. Online it uses the Render backend.
 * If Render gives your backend a different address, change ONLINE_API below.
 */
const LOCAL_API = "http://127.0.0.1:8000";
const ONLINE_API = "https://devl-rail-backend.onrender.com";

const isLocal = ["localhost", "127.0.0.1", ""].includes(window.location.hostname);
window.API_BASE = isLocal ? LOCAL_API : ONLINE_API;
