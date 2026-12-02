// src/hooks/shared/useGenerationModels.ts
// KI-Auswahl (Anbieter + Modell) für Fragen- und Folienformular (SCRUM-71).
// Lädt die freigegebenen Modelle vom Backend und prüft die Auswahl.
// Die Auswahl selbst liegt im jeweiligen Formular; der Hook meldet Änderungen über onSelectionChange.

import { useEffect, useRef, useState } from 'react';

import {
  getGenerationModels,
  type GenerationModel,
  type GenerationProvider,
} from '../../services/generationModelsApi';

export interface GenerationSelection {
  provider: GenerationProvider;
  model: string;
}

// 'load': Auswahl nach dem Laden angepasst. 'user': Nutzer hat gewählt.
export type SelectionChangeSource = 'load' | 'user';

interface UseGenerationModelsProps {
  selection: GenerationSelection;
  onSelectionChange: (
    next: GenerationSelection,
    source: SelectionChangeSource,
  ) => void;
  // Während eine Generierung läuft, darf die Auswahl nicht geändert werden.
  isLocked?: boolean;
}

export interface UseGenerationModelsReturn {
  models: GenerationModel[];
  modelsLoading: boolean;
  modelsError: string | null;
  selectionError: string | null;
  selectionValid: boolean;
  reloadModels: () => void;
  setProvider: (provider: GenerationProvider) => void;
  setModel: (model: string) => void;
  // Vor dem Absenden: setzt eine verständliche Meldung und gibt zurück, ob die Auswahl gültig ist.
  checkSelectionBeforeSubmit: () => boolean;
}

export function useGenerationModels({
  selection,
  onSelectionChange,
  isLocked = false,
}: UseGenerationModelsProps): UseGenerationModelsReturn {
  const [models, setModels] = useState<GenerationModel[]>([]);
  const [modelsLoading, setModelsLoading] = useState(true);
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [selectionError, setSelectionError] = useState<string | null>(null);
  const [modelsReload, setModelsReload] = useState(0);

  // Immer die aktuelle Auswahl und den aktuellen Callback, auch im asynchronen Laden.
  const selectionRef = useRef(selection);
  selectionRef.current = selection;
  const onChangeRef = useRef(onSelectionChange);
  onChangeRef.current = onSelectionChange;

  // Optionen ausschließlich vom Backend laden.
  useEffect(() => {
    let cancelled = false;

    const loadModels = async (): Promise<void> => {
      setModelsLoading(true);
      setModelsError(null);
      setSelectionError(null);

      try {
        const response = await getGenerationModels();

        if (cancelled) return;

        const nextModels = response.models;
        setModels(nextModels);

        const previous = selectionRef.current;
        const currentProvider = previous.provider ?? 'openai';

        const providerExists = nextModels.some(
          (entry) => entry.provider === currentProvider,
        );

        // Einen vorhandenen Anbieter bei erneuter Prüfung beibehalten.
        // Bei Ausfall nicht unbemerkt auf einen anderen Anbieter wechseln.
        const provider = providerExists
          ? currentProvider
          : (
              nextModels.find((entry) => entry.provider === 'openai') ??
              nextModels[0]
            )?.provider ?? 'openai';

        const availableModels = nextModels.filter(
          (entry) => entry.provider === provider && entry.available,
        );

        const currentModel = availableModels.find(
          (entry) => entry.model === previous.model,
        );

        const model = currentModel?.model ?? availableModels[0]?.model ?? '';

        if (previous.provider !== provider || previous.model !== model) {
          onChangeRef.current({ provider, model }, 'load');
        }
      } catch {
        if (cancelled) return;

        setModels([]);
        setModelsError(
          'Die KI-Anbieter konnten nicht geladen werden. ' +
            'Bitte die Verbindung prüfen und erneut versuchen.',
        );
      } finally {
        if (!cancelled) {
          setModelsLoading(false);
        }
      }
    };

    void loadModels();

    return () => {
      cancelled = true;
    };
  }, [modelsReload]);

  const selectionValid =
    !modelsLoading &&
    modelsError === null &&
    models.some(
      (entry) =>
        entry.provider === selection.provider &&
        entry.model === selection.model &&
        entry.available,
    );

  const reloadModels = (): void => {
    if (isLocked || modelsLoading) return;

    // Sofort sperren, bevor der neue Lade-Effekt ausgeführt wird.
    setModelsLoading(true);
    setModelsError(null);
    setSelectionError(null);
    setModelsReload((previous) => previous + 1);
  };

  const setProvider = (provider: GenerationProvider): void => {
    if (isLocked || modelsLoading || modelsError) return;

    const providerExists = models.some((entry) => entry.provider === provider);

    if (!providerExists) {
      setSelectionError('Dieser KI-Anbieter wird vom Server nicht angeboten.');
      return;
    }

    const firstAvailable = models.find(
      (entry) => entry.provider === provider && entry.available,
    );

    const unavailableReason = models.find(
      (entry) => entry.provider === provider && entry.reason,
    )?.reason;

    setSelectionError(
      firstAvailable
        ? null
        : unavailableReason ??
            'Für diesen Anbieter ist momentan kein Modell verfügbar.',
    );

    const previous = selectionRef.current;
    const currentModel = models.find(
      (entry) =>
        entry.provider === provider &&
        entry.model === previous.model &&
        entry.available,
    );

    onSelectionChange(
      {
        provider,
        model:
          previous.provider === provider && currentModel
            ? currentModel.model
            : firstAvailable?.model ?? '',
      },
      'user',
    );
  };

  const setModel = (model: string): void => {
    if (isLocked || modelsLoading || modelsError) return;

    const selectedModel = models.find(
      (entry) => entry.provider === selection.provider && entry.model === model,
    );

    if (!selectedModel?.available) {
      setSelectionError(
        selectedModel?.reason ??
          'Dieses Modell ist nicht verfügbar oder nicht freigegeben.',
      );
      onSelectionChange({ provider: selection.provider, model: '' }, 'user');
      return;
    }

    setSelectionError(null);
    onSelectionChange(
      { provider: selection.provider, model: selectedModel.model },
      'user',
    );
  };

  const checkSelectionBeforeSubmit = (): boolean => {
    if (selectionValid) {
      setSelectionError(null);
      return true;
    }

    const unavailableReason = models.find(
      (entry) =>
        entry.provider === selection.provider &&
        (!selection.model || entry.model === selection.model) &&
        !entry.available &&
        entry.reason,
    )?.reason;

    setSelectionError(
      modelsLoading
        ? 'Die KI-Anbieter werden noch geladen.'
        : modelsError ??
            unavailableReason ??
            'Bitte einen verfügbaren KI-Anbieter und ein Modell auswählen.',
    );
    return false;
  };

  return {
    models,
    modelsLoading,
    modelsError,
    selectionError,
    selectionValid,
    reloadModels,
    setProvider,
    setModel,
    checkSelectionBeforeSubmit,
  };
}
