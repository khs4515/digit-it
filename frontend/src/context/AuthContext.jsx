import { createContext, useContext, useEffect, useState } from 'react';
import { api, getToken, setToken } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const cached = localStorage.getItem('sp_user');
      return cached ? JSON.parse(cached) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(Boolean(getToken()));

  useEffect(() => {
    let active = true;
    async function hydrate() {
      if (!getToken()) {
        setLoading(false);
        return;
      }
      try {
        const me = await api.get('/auth/me');
        if (active) {
          setUser(me);
          localStorage.setItem('sp_user', JSON.stringify(me));
        }
      } catch {
        if (active) {
          setUser(null);
          setToken(null);
          localStorage.removeItem('sp_user');
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    hydrate();
    return () => {
      active = false;
    };
  }, []);

  async function login(email, password, captcha = {}, role = '') {
    const data = await api.post('/auth/login', { email, password, role, ...captcha });
    setToken(data.access_token);
    setUser(data.user);
    localStorage.setItem('sp_user', JSON.stringify(data.user));
    return data.user;
  }

  async function register(payload) {
    const data = await api.post('/auth/register', payload);
    setToken(data.access_token);
    setUser(data.user);
    localStorage.setItem('sp_user', JSON.stringify(data.user));
    return data.user;
  }

  function logout() {
    setToken(null);
    setUser(null);
    localStorage.removeItem('sp_user');
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
