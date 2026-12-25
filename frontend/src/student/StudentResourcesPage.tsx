import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BookOpen, Eye, Play, Search, Sparkles } from 'lucide-react';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { useToast } from '../contexts/ToastContext';
import { apiRequest } from '../services/api';

interface TemplateItem {
  id: string;
  slug: string;
  title: string;
  category: string;
  difficulty: string;
  description: string;
  code_content: string;
  default_stdin: string;
  concepts: string[];
}

export const StudentResourcesPage: React.FC = () => {
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('All');

  useEffect(() => {
    apiRequest<TemplateItem[]>('/student/visualizer/templates')
      .then(setTemplates)
      .catch((err) => showToast(err.message || 'Failed to load learning resources', 'error'))
      .finally(() => setLoading(false));
  }, []);

  const categories = useMemo(() => {
    const cats = Array.from(new Set(templates.map((t) => t.category)));
    return ['All', ...cats];
  }, [templates]);

  const filtered = useMemo(() => {
    return templates.filter((t) => {
      const matchesCat = categoryFilter === 'All' || t.category === categoryFilter;
      const q = search.trim().toLowerCase();
      const matchesSearch =
        !q ||
        t.title.toLowerCase().includes(q) ||
        t.description.toLowerCase().includes(q) ||
        t.concepts.some((c) => c.toLowerCase().includes(q));
      return matchesCat && matchesSearch;
    });
  }, [templates, categoryFilter, search]);

  if (loading) return <LoadingSpinner label="Loading learning resources..." />;

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-white border border-neutral-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-orange-600">
            <BookOpen className="w-3.5 h-3.5" /> Interactive Python Library
          </span>
          <h1 className="text-2xl font-bold text-neutral-900 mt-1">Learning Resources</h1>
          <p className="text-sm text-neutral-500 mt-0.5">
            Explore curated Python programs covering variables, loops, conditionals, recursion, and data structures. Launch any lesson directly in the Code Visualizer.
          </p>
        </div>

        <button
          onClick={() => navigate('/student/visualizer')}
          className="inline-flex items-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white px-4 py-2.5 text-sm font-semibold shadow-sm shrink-0 transition"
        >
          <Eye className="w-4 h-4" /> Open Blank Visualizer
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 text-neutral-400 absolute left-3.5 top-3" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search Python topics, loops, recursion, tuples..."
            className="w-full rounded-xl border border-neutral-200 bg-white pl-10 pr-4 py-2 text-sm outline-none focus:border-orange-500"
          />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {categories.map((cat) => (
            <button
              key={cat}
              onClick={() => setCategoryFilter(cat)}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition ${
                categoryFilter === cat
                  ? 'bg-neutral-900 text-white'
                  : 'bg-white border border-neutral-200 text-neutral-700 hover:bg-neutral-100'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {/* Resource Cards */}
      {filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-10 text-center text-sm text-neutral-500">
          No learning templates matched your filter.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((tpl) => (
            <div
              key={tpl.id}
              className="rounded-2xl bg-white border border-neutral-200 p-5 shadow-sm flex flex-col justify-between gap-4 hover:border-orange-300 transition"
            >
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-orange-600">
                      {tpl.category}
                    </span>
                    <h2 className="text-base font-bold text-neutral-900 mt-0.5">{tpl.title}</h2>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold capitalize ${
                      tpl.difficulty === 'beginner'
                        ? 'bg-emerald-100 text-emerald-700'
                        : tpl.difficulty === 'intermediate'
                        ? 'bg-amber-100 text-amber-800'
                        : 'bg-rose-100 text-rose-700'
                    }`}
                  >
                    {tpl.difficulty}
                  </span>
                </div>

                <p className="text-xs text-neutral-600 leading-relaxed">{tpl.description}</p>

                <pre className="rounded-xl bg-neutral-900 text-neutral-100 p-3 text-[11px] font-mono overflow-x-auto max-h-36 leading-relaxed">
                  {tpl.code_content}
                </pre>

                <div className="flex flex-wrap gap-1">
                  {tpl.concepts.map((c) => (
                    <span key={c} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-orange-50 text-orange-700 text-[11px] font-medium">
                      <Sparkles className="w-2.5 h-2.5" /> {c}
                    </span>
                  ))}
                </div>
              </div>

              <button
                onClick={() => navigate(`/student/visualizer?template=${encodeURIComponent(tpl.slug)}`)}
                className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-orange-600 hover:bg-orange-700 text-white py-2 text-xs font-semibold transition"
              >
                <Play className="w-3.5 h-3.5" /> Step Through in Code Visualizer
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
