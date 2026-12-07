// Übersetzt technische Fehler-Objekte in verständliche Fehlermeldungen für die UI.
import { AppError, ApiError, NetworkError } from './AppErrors';
import { ERROR_CODE_MESSAGES } from './errorCodes';

export const getUserFriendlyMessage = (error: unknown): string => {
  if (error instanceof NetworkError) {
    return error.message || 'Backend nicht erreichbar. Bitte prüfen Sie Ihre Internetverbindung.';
  }

  if (error instanceof ApiError) {
    // Zuerst bekannte Backend-Codes mappen
    const mapped = ERROR_CODE_MESSAGES[error.code];
    if (mapped) return mapped;

    // Generische Status-Fallbacks
    if (error.statusCode === 404) return 'Die angeforderte Ressource wurde nicht gefunden.';
    if (error.statusCode === 403) return 'Sie haben keine Berechtigung für diese Aktion.';
    if (error.statusCode === 422) return 'Bitte prüfen Sie Ihre Eingaben und versuchen Sie es erneut.';
    if (error.statusCode && error.statusCode >= 500) {
      return 'Ein Serverfehler ist aufgetreten. Bitte versuchen Sie es später erneut.';
    }

    return error.message;
  }

  if (error instanceof AppError) return error.message;
  if (error instanceof Error) return error.message;
  if (typeof error === 'string') return error;

  return 'Ein unerwarteter Fehler ist aufgetreten.';
};

export const getRegistrationErrorMessage = (error: unknown): string => {
  if (error instanceof ApiError && error.code === 'auth_username_exists') {
    return 'Dieser Benutzername ist bereits vergeben.';
  }
  if (error instanceof ApiError && error.code === 'auth_email_exists') {
    return 'Diese E-Mail-Adresse ist bereits registriert.';
  }

  // Fallback für ältere Backend-Fehler ohne code-Feld
  if (error instanceof ApiError && error.statusCode === 409) {
    const msg = error.message.toLowerCase();
    if (msg.includes('username')) return 'Dieser Benutzername ist bereits vergeben.';
    if (msg.includes('email')) return 'Diese E-Mail-Adresse ist bereits registriert.';
  }

  return getUserFriendlyMessage(error);
};

export function getLoginErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.code === 'auth_invalid_credentials') {
    return 'Benutzername oder Passwort sind nicht korrekt.';
  }

  // Fallback für ältere Backend-Fehler ohne code-Feld
  if (error instanceof ApiError && error.statusCode === 401) {
    return 'Benutzername oder Passwort sind nicht korrekt.';
  }

  return getUserFriendlyMessage(error);
}

export function getResetPasswordErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.statusCode === 400) {
    return 'Der Reset-Link ist ungültig oder abgelaufen. Bitte fordern Sie einen neuen an.';
  }

  return getUserFriendlyMessage(error);
}

export function getChangePasswordErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.statusCode === 400) {
    const msg = error.message.toLowerCase();
    if (msg.includes('current password') || msg.includes('incorrect')) {
      return 'Das aktuelle Passwort ist nicht korrekt.';
    }
  }

  return getUserFriendlyMessage(error);
}

// Fehler der LV-Endpunkte (/api/courses) verständlich machen.
export function getCourseErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.statusCode === 409) {
    return 'Eine Lehrveranstaltung mit diesem Namen gibt es bereits.';
  }

  if (error instanceof ApiError && error.statusCode === 404) {
    return 'Diese Lehrveranstaltung gibt es nicht mehr.';
  }

  return getUserFriendlyMessage(error);
}

// Fehler beim Starten einer Generierung (Fragen oder Folien) verständlich machen.
// Das Backend antwortet mit HTTP 422 und einem deutschen Text, wenn Anbieter oder Modell
// auf dem Server nicht freigegeben sind (SCRUM-70/71). Diesen Text direkt anzeigen.
export function getGenerationErrorMessage(error: unknown): string {
  if (
    error instanceof ApiError &&
    error.statusCode === 422 &&
    error.message.includes('nicht freigegeben')
  ) {
    return error.message;
  }

  return getUserFriendlyMessage(error);
}

// Fehler der Evaluierungs-Endpunkte (/api/evaluation, SCRUM-20) verständlich machen.
// Deutsche 422-Texte des Backends (z. B. „Das Test-Set enthält keine Fragen.“ oder ein nicht
// freigegebenes Modell) direkt anzeigen; englische Pydantic-Meldungen nicht.
export function getEvaluationErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.statusCode === 422) {
    if (error.message.includes('at most')) {
      return 'Ein Test-Set darf höchstens 100 Fragen enthalten.';
    }
    // Pydantic-Fehler kommen als Liste (code validation_error), eigene Texte als String.
    if (error.code !== 'validation_error' && error.message) {
      return error.message;
    }
  }

  if (error instanceof ApiError && error.statusCode === 404) {
    return 'Dieser Eintrag existiert nicht mehr. Bitte laden Sie die Seite neu.';
  }

  return getUserFriendlyMessage(error);
}
