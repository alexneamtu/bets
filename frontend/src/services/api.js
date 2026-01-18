import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const API_TIMEOUT = import.meta.env.VITE_API_TIMEOUT || 10000;

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: API_TIMEOUT,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Add request interceptor for error handling
api.interceptors.response.use(
  response => response,
  error => {
    if (error.response) {
      console.error('API Error:', error.response.status, error.response.data);
    } else if (error.request) {
      console.error('Network Error:', error.message);
    }
    return Promise.reject(error);
  }
);

export const fetchMatches = async () => {
  try {
    const response = await api.get('/api/matches');
    return response.data.matches;
  } catch (error) {
    console.error('Error fetching matches:', error);
    throw error;
  }
};

export const analyzeMatch = async (matchId) => {
  try {
    const response = await api.post(`/api/analyze/${matchId}`);
    return response.data;
  } catch (error) {
    console.error(`Error analyzing match ${matchId}:`, error);
    throw error;
  }
};

export default api;
