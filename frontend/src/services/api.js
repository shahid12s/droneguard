import axios from 'axios';

const DEFAULT_DEV_API = import.meta.env.DEV ? 'http://127.0.0.1:8000' : '';
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || DEFAULT_DEV_API).replace(/\/+$/, '');

export const apiClient = axios.create({
  baseURL: API_BASE_URL || undefined,
  timeout: 15000,
});

apiClient.interceptors.request.use((config) => {
  if (!API_BASE_URL) {
    return Promise.reject(
      new Error('VITE_API_BASE_URL is not configured. Set it in your deployment environment variables.')
    );
  }
  return config;
});

export function getApiErrorMessage(error, fallback = 'Request failed. Please verify the backend is running.') {
  if (error?.response?.data?.detail) {
    return typeof error.response.data.detail === 'string'
      ? error.response.data.detail
      : JSON.stringify(error.response.data.detail);
  }
  if (error?.code === 'ECONNABORTED') {
    return 'Request timed out. The backend or Gemini API took too long to respond.';
  }
  if (error?.message === 'Network Error') {
    return `Cannot reach backend at ${API_BASE_URL || 'configured API URL'}. Verify the backend server and CORS settings.`;
  }
  return error?.message || fallback;
}

export async function checkBackendHealth() {
  const { data } = await apiClient.get('/health');
  return data;
}

export async function getStats() {
  const { data } = await apiClient.get('/api/stats');
  return data;
}

export async function getFrames(params = {}) {
  const cleaned = Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== '' && value !== null && value !== undefined)
  );
  const { data } = await apiClient.get('/api/frames', { params: cleaned });
  return data;
}

export async function getFrameDetail(frameId) {
  const { data } = await apiClient.get(`/api/frames/${encodeURIComponent(frameId)}`);
  return data;
}

export async function getDetections(params = {}) {
  const cleaned = Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== '' && value !== null && value !== undefined)
  );
  const { data } = await apiClient.get('/api/detections', { params: cleaned });
  return data;
}

export async function getAlerts(params = {}) {
  const cleaned = Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== '' && value !== null && value !== undefined)
  );
  const { data } = await apiClient.get('/api/alerts', { params: cleaned });
  return data;
}

export async function updateAlertStatus(alertId, status) {
  const { data } = await apiClient.patch(`/api/alerts/${alertId}/status`, { status });
  return data;
}

export async function indexFrames() {
  const { data } = await apiClient.post('/api/index-frames');
  return data;
}

export async function analyzeFrame(frameId, forceRefresh = false) {
  const { data } = await apiClient.post(
    '/api/analyze-frame',
    { frame_id: frameId, force_refresh: forceRefresh },
    { timeout: 60000 }
  );
  return data;
}

export async function analyzeAll(forceRefresh = false) {
  const { data } = await apiClient.post(
    '/api/analyze-all',
    null,
    { params: { force_refresh: forceRefresh }, timeout: 180000 }
  );
  return data;
}

export async function evaluateAlerts() {
  const { data } = await apiClient.post('/api/evaluate-alerts');
  return data;
}

export async function askAssistant(question) {
  const { data } = await apiClient.post('/api/ask', { question }, { timeout: 60000 });
  return data;
}
