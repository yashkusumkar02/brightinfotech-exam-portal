import React from 'react';
import { Loader2 } from 'lucide-react';

export const LoadingSpinner: React.FC<{ label?: string }> = ({ label = 'Loading...' }) => (
  <div className="flex flex-col items-center justify-center py-12 text-slate-500 dark:text-slate-400">
    <Loader2 className="w-8 h-8 animate-spin text-indigo-600 mb-2" />
    <span className="text-sm font-medium">{label}</span>
  </div>
);
