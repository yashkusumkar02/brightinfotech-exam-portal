import React, { createContext, useContext, useEffect, useState } from 'react';
import { apiRequest } from '../services/api';
import { AuthUser, UserRole } from '../types';

interface AuthContextValue {
  user: AuthUser | null;
  role: UserRole | null;
  loading: boolean;
  loginAdmin: (email: string, password: string) => Promise<void>;
  loginStudent: (identifier: string, password: string) => Promise<void>;
  refreshUser: () => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [role, setRole] = useState<UserRole | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = async () => {
    const token = localStorage.getItem('bit_token');
    const savedRole = localStorage.getItem('bit_role') as UserRole | null;
    if (!token || !savedRole) return;
    const mePath = savedRole === 'admin' ? '/auth/admin/me' : '/auth/student/me';
    try {
      const profile = await apiRequest<AuthUser & { role: UserRole }>(mePath);
      setUser(profile);
      setRole(savedRole);
    } catch {
      // Keep existing state
    }
  };

  useEffect(() => {
    const token = localStorage.getItem('bit_token');
    const savedRole = localStorage.getItem('bit_role') as UserRole | null;
    if (!token || !savedRole) {
      setLoading(false);
      return;
    }

    const mePath = savedRole === 'admin' ? '/auth/admin/me' : '/auth/student/me';
    apiRequest<AuthUser & { role: UserRole }>(mePath)
      .then((profile) => {
        setUser(profile);
        setRole(savedRole);
      })
      .catch(() => {
        localStorage.removeItem('bit_token');
        localStorage.removeItem('bit_role');
      })
      .finally(() => setLoading(false));
  }, []);

  const loginAdmin = async (email: string, password: string) => {
    const res = await apiRequest<{ access_token: string; role: UserRole; user: AuthUser }>(
      '/auth/admin/login',
      { method: 'POST', body: JSON.stringify({ email, password }) },
    );
    localStorage.setItem('bit_token', res.access_token);
    localStorage.setItem('bit_role', 'admin');
    setUser(res.user);
    setRole('admin');
  };

  const loginStudent = async (identifier: string, password: string) => {
    const res = await apiRequest<{ access_token: string; role: UserRole; user: AuthUser }>(
      '/auth/student/login',
      { method: 'POST', body: JSON.stringify({ identifier, password }) },
    );
    localStorage.setItem('bit_token', res.access_token);
    localStorage.setItem('bit_role', 'student');
    setUser(res.user);
    setRole('student');
  };

  const logout = () => {
    apiRequest('/auth/logout', { method: 'POST' }).catch(() => {});
    localStorage.removeItem('bit_token');
    localStorage.removeItem('bit_role');
    setUser(null);
    setRole(null);
  };

  return (
    <AuthContext.Provider value={{ user, role, loading, loginAdmin, loginStudent, refreshUser, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
