import { Header, Spinner } from "@/lib/components";

/**
 * Static shell of the tracker (no data): rendered on the server while the
 * session is checked and while the page waits for its search params, so the
 * heading paints with the HTML instead of after hydration.
 */
export function TrackerShell() {
  return (
    <div className="font-sans text-gray-800 antialiased bg-gray-50 min-h-screen flex flex-col">
      <Header />
      <main className="flex-1 max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8">
        <div className="mb-8">
          <h1 className="text-2xl sm:text-3xl font-bold text-gray-900">Pipeline de Talento</h1>
          <p className="mt-1 text-sm text-gray-500">
            Gestiona los candidatos, su estado y etapa en el proceso de selección.
          </p>
        </div>
        <div className="flex flex-col items-center justify-center py-20" role="status">
          <Spinner className="w-8 h-8 text-indigo-600" />
          <p className="mt-4 text-sm text-gray-500">Cargando candidatos...</p>
        </div>
      </main>
    </div>
  );
}
