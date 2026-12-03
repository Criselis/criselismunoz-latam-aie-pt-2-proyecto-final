"use client";

/**
 * Create-candidate modal for the pipeline (/tracker).
 *
 * Loaded on demand with next/dynamic from page.tsx: most visits to the
 * pipeline only read the table, so the form's code is fetched only when
 * someone clicks "Nuevo candidato". It also owns the form state, so typing
 * here no longer re-renders the candidate table behind it.
 */

import { useState, type FormEvent } from "react";
import { createRecord } from "@/lib/api";
import { friendlyError } from "@/lib/errors";
import type { RecordCreate } from "@/lib/types";
import { Spinner, CloseIcon } from "@/lib/components";

const EMPTY_CANDIDATE: RecordCreate = {
  full_name: "",
  email: "",
  phone: "",
  position: "",
  experience_years: 0,
  linkedin_url: "",
  cv_url: "",
};

type Props = {
  onClose: () => void;
  onCreated: () => void;
};

export default function CreateCandidateModal({ onClose, onCreated }: Props) {
  const [newCandidate, setNewCandidate] = useState<RecordCreate>(EMPTY_CANDIDATE);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const handleCreateSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      await createRecord(newCandidate);
      onCreated();
    } catch (err) {
      setCreateError(friendlyError(err, "Error al crear candidato"));
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto">
      <div className="flex items-center justify-center min-h-screen px-4 pt-4 pb-20 text-center">
        <div className="fixed inset-0 bg-black/40 transition-opacity" onClick={onClose} />
        <div className="relative bg-white rounded-2xl shadow-xl max-w-lg w-full p-6 sm:p-8 text-left">
          <div className="flex items-center justify-between mb-6">
            <h2 className="text-xl font-bold text-gray-900">Nuevo candidato</h2>
            <button
              onClick={onClose}
              className="text-gray-400 hover:text-gray-600 transition-colors"
              aria-label="Cerrar"
            >
              <CloseIcon />
            </button>
          </div>

          <form onSubmit={handleCreateSubmit} className="space-y-4">
            <div>
              <label htmlFor="full_name" className="block text-sm font-medium text-gray-700 mb-1">
                Nombre completo <span className="text-red-500">*</span>
              </label>
              <input
                id="full_name"
                type="text"
                required
                value={newCandidate.full_name}
                onChange={(e) => setNewCandidate((prev) => ({ ...prev, full_name: e.target.value }))}
                className="w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none"
                placeholder="María García López"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="email" className="block text-sm font-medium text-gray-700 mb-1">
                  Email <span className="text-red-500">*</span>
                </label>
                <input
                  id="email"
                  type="email"
                  required
                  value={newCandidate.email}
                  onChange={(e) => setNewCandidate((prev) => ({ ...prev, email: e.target.value }))}
                  className="w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none"
                  placeholder="maria@ejemplo.com"
                />
              </div>
              <div>
                <label htmlFor="phone" className="block text-sm font-medium text-gray-700 mb-1">
                  Teléfono <span className="text-red-500">*</span>
                </label>
                <input
                  id="phone"
                  type="text"
                  required
                  value={newCandidate.phone}
                  onChange={(e) => setNewCandidate((prev) => ({ ...prev, phone: e.target.value }))}
                  className="w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none"
                  placeholder="+34 612 345 678"
                />
              </div>
            </div>

            <div>
              <label htmlFor="position" className="block text-sm font-medium text-gray-700 mb-1">
                Puesto <span className="text-red-500">*</span>
              </label>
              <input
                id="position"
                type="text"
                required
                value={newCandidate.position}
                onChange={(e) => setNewCandidate((prev) => ({ ...prev, position: e.target.value }))}
                className="w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none"
                placeholder="Ingeniero de Software Senior"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="experience_years" className="block text-sm font-medium text-gray-700 mb-1">
                  Años de experiencia <span className="text-red-500">*</span>
                </label>
                <input
                  id="experience_years"
                  type="number"
                  required
                  min={0}
                  max={50}
                  value={newCandidate.experience_years}
                  onChange={(e) => setNewCandidate((prev) => ({ ...prev, experience_years: Number(e.target.value) }))}
                  className="w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none"
                />
              </div>
              <div>
                <label htmlFor="linkedin_url" className="block text-sm font-medium text-gray-700 mb-1">
                  LinkedIn
                </label>
                <input
                  id="linkedin_url"
                  type="url"
                  value={newCandidate.linkedin_url || ""}
                  onChange={(e) => setNewCandidate((prev) => ({ ...prev, linkedin_url: e.target.value }))}
                  className="w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none"
                  placeholder="https://linkedin.com/in/maria"
                />
              </div>
            </div>

            <div>
              <label htmlFor="cv_url" className="block text-sm font-medium text-gray-700 mb-1">
                URL del CV
              </label>
              <input
                id="cv_url"
                type="url"
                value={newCandidate.cv_url || ""}
                onChange={(e) => setNewCandidate((prev) => ({ ...prev, cv_url: e.target.value }))}
                className="w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm focus:ring-2 focus:ring-indigo-200 focus:border-indigo-500 outline-none"
                placeholder="https://drive.google.com/..."
              />
            </div>

            {createError && (
              <div className="bg-red-50 border border-red-200 rounded-lg p-3">
                <p className="text-sm text-red-700">{createError}</p>
              </div>
            )}

            <div className="flex gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="flex-1 px-4 py-2.5 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={creating}
                className="flex-1 px-4 py-2.5 text-sm font-semibold text-white bg-indigo-700 rounded-lg hover:bg-indigo-800 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2"
              >
                {creating && <Spinner className="w-4 h-4" />}
                {creating ? "Creando..." : "Crear candidato"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
