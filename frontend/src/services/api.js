import axios from 'axios';

const API_BASE_URL = 'http://localhost:8000';

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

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
