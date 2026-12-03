import { ApiError } from "@/lib/errors";

/** Turns API errors into Spanish copy for the incidents screens (page and create modal). */
export function friendlyError(error: unknown, fallback: string) {
  const labels: Record<string, string> = {
    title: "Título",
    description: "Descripción",
    category: "Categoría",
    status: "Estado",
    origin: "Origen",
    branch: "Sede",
    open: "abierta",
    in_progress: "en progreso",
    resolved: "resuelta",
    discarded: "descartada",
  };

  if (error instanceof ApiError && error.status >= 500) {
    return "El servidor no pudo completar la operación. Inténtalo de nuevo en unos minutos.";
  }
  if (error instanceof Error) {
    return Object.entries(labels).reduce(
      (message, [technicalValue, readableValue]) => message.replaceAll(technicalValue, readableValue),
      error.message.replaceAll("Value error, ", ""),
    );
  }
  return fallback;
}
