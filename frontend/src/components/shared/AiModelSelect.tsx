// src/components/shared/AiModelSelect.tsx
// KI-Auswahl (Anbieter + Modell) für Fragen- und Folienformular (SCRUM-71).
// Logik: useGenerationModels. Dezentes Menü, das die aktuelle Wahl zeigt und sich bei Problemen von selbst öffnet.

import React from 'react';
import { Sparkles } from 'lucide-react';

import type {
  GenerationModel,
  GenerationProvider,
} from '../../services/generationModelsApi';
import { ErrorBanner } from './ErrorBanner';

export const PROVIDER_LABELS: Record<GenerationProvider, string> = {
  openai: 'OpenAI',
  ollama: 'Ollama (lokal)',
};

interface AiModelSelectProps {
  models: GenerationModel[];
  modelsLoading: boolean;
  modelsError: string | null;
  selectionError: string | null;
  provider: string;
  model: string;
  // Während der Generierung gesperrt.
  disabled?: boolean;
  setProvider: (provider: GenerationProvider) => void;
  setModel: (model: string) => void;
  reloadModels: () => void;
  // Präfix für die Feld-IDs, damit sie pro Seite eindeutig sind (z. B. "slides-").
  idPrefix?: string;
}

export const AiModelSelect: React.FC<AiModelSelectProps> = ({
  models,
  modelsLoading,
  modelsError,
  selectionError,
  provider,
  model,
  disabled = false,
  setProvider,
  setModel,
  reloadModels,
  idPrefix = '',
}) => {
  // Anbieter ausschließlich aus der Backend-Antwort ableiten.
  const providers = Array.from(new Set(models.map((entry) => entry.provider)));

  const selectedModels = models.filter((entry) => entry.provider === provider);
  const availableSelectedModels = selectedModels.filter((entry) => entry.available);
  const hasAvailableModel = models.some((entry) => entry.available);
  const hasSelectedProvider = providers.some((entry) => entry === provider);
  const hasSelectedModel = selectedModels.some((entry) => entry.model === model);

  const selectionDisabled = disabled || modelsLoading || Boolean(modelsError);

  // KI-Menü aufklappen und markieren, wenn dort etwas zu beachten ist.
  const needsAttention = Boolean(
    modelsError || selectionError || (!modelsLoading && !hasAvailableModel),
  );

  // Aktuelle Wahl für die Kopfzeile, damit man sie auch zugeklappt sieht.
  const summary = [
    hasSelectedProvider ? PROVIDER_LABELS[provider as GenerationProvider] : '',
    hasSelectedModel ? model : '',
  ].filter(Boolean).join(' · ');

  const handleProviderChange = (event: React.ChangeEvent<HTMLSelectElement>): void => {
    const value = event.target.value;
    if (value === 'openai' || value === 'ollama') {
      setProvider(value);
    }
  };

  return (
    <details className="form-advanced form-advanced--ai" open={needsAttention}>
      <summary className="form-advanced-summary">
        <Sparkles className="form-advanced-icon" aria-hidden="true" />
        KI-Auswahl
        {summary && <span className="form-advanced-hint">{summary}</span>}
        {needsAttention && <span className="form-advanced-warning">Bitte prüfen</span>}
      </summary>
      <div className="form-advanced-body">
        <div className="form-row">
          <p className="form-section-title">KI-Auswahl</p>

          <p className="form-helper">
            Wählen Sie den KI-Anbieter und ein vom Server freigegebenes Modell aus.
          </p>

          {modelsLoading && (
            <p className="form-helper" role="status">
              KI-Anbieter und Modelle werden geladen …
            </p>
          )}

          <ErrorBanner message={modelsError} />

          <div className="form-grid form-grid--2">
            <div className="form-group">
              <label className="form-label" htmlFor={`${idPrefix}provider`}>
                KI-Anbieter
              </label>

              <select
                id={`${idPrefix}provider`}
                name="provider"
                className="form-input"
                value={hasSelectedProvider ? provider : ''}
                onChange={handleProviderChange}
                disabled={selectionDisabled || providers.length === 0}
                required
              >
                <option value="" disabled>
                  Anbieter auswählen
                </option>

                {providers.map((entry) => (
                  <option key={entry} value={entry}>
                    {PROVIDER_LABELS[entry]}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor={`${idPrefix}model`}>
                Modell
              </label>

              <select
                id={`${idPrefix}model`}
                name="model"
                className="form-input"
                value={hasSelectedModel ? model : ''}
                onChange={(event) => setModel(event.target.value)}
                disabled={selectionDisabled || availableSelectedModels.length === 0}
                required
              >
                <option value="" disabled>
                  {selectedModels.length > 0 && availableSelectedModels.length === 0
                    ? 'Kein verfügbares Modell'
                    : 'Modell auswählen'}
                </option>

                {selectedModels.map((entry) => (
                  <option
                    key={`${entry.provider}:${entry.model}`}
                    value={entry.model}
                    disabled={!entry.available}
                  >
                    {entry.model}
                    {!entry.available ? ' – nicht verfügbar' : ''}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {!modelsLoading &&
            !modelsError &&
            selectedModels
              .filter((entry) => !entry.available)
              .map((entry) => (
                <p key={`${entry.provider}:${entry.model}:reason`} className="form-helper">
                  {entry.model}: {entry.reason ?? 'Momentan nicht verfügbar.'}
                </p>
              ))}

          {!modelsLoading && !modelsError && !hasAvailableModel && (
            <p className="form-error-message" role="status">
              Es ist momentan kein KI-Modell verfügbar. Prüfen Sie die Konfiguration
              beziehungsweise die Verbindung zum KI-Dienst.
            </p>
          )}

          {!modelsLoading &&
            !modelsError &&
            provider === 'ollama' &&
            availableSelectedModels.length > 0 && (
              <p className="form-helper">
                Die Generierung erfolgt über den lokalen Ollama-Dienst. Ollama muss während der
                Generierung laufen.
              </p>
            )}

          <ErrorBanner message={selectionError} />

          <button
            type="button"
            className="secondary-button form-inline-action"
            onClick={reloadModels}
            disabled={disabled || modelsLoading}
          >
            {modelsLoading ? 'Verfügbarkeit wird geprüft …' : 'Verfügbarkeit erneut prüfen'}
          </button>
        </div>
      </div>
    </details>
  );
};
