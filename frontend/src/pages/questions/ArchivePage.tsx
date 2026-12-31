// src/pages/ArchivePage.tsx
// Orchestrator: schaltet zwischen Themen-Liste und Detail-Ansicht und steuert den Lösch-Dialog.

import React, { useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ConfirmDialog, RenameDialog } from '../../components/shared';
import { useJobContext } from '../../context/JobContext';
import { readArchiveCollectionId, readArchiveCourseIds } from '../../utils/archiveUrl';
import { useArchiveWorkflow } from '../../hooks/questions/useArchiveWorkflow';
import { useUnsavedChanges } from '../../hooks/shared/useUnsavedChanges';
import { ArchiveTopicListView } from './ArchiveTopicListView';
import { ArchiveQuestionDetailView } from './ArchiveQuestionDetailView';

export const ArchivePage: React.FC = () => {
  // Die LV-Verwaltung öffnet das Archiv mit vorgewählter LV, die Startseite direkt eine Sammlung.
  const [searchParams] = useSearchParams();
  const [initialCourseIds] = React.useState(() => readArchiveCourseIds(searchParams));
  const [initialRequestId] = React.useState(() => readArchiveCollectionId(searchParams));

  // Hook verwaltet den kompletten Workflow: Themen laden, Fragen eines Themas anzeigen, Bearbeitung
  const {
    courses = [],
    coursesError = null,
    selectedCourseIds = [],
    filterUnassigned = false,
    groupedTopics = {},
    handleSelectAll,
    handleSelectUnassigned,
    handleToggleCourse,
    topics,
    isLoadingTopics,
    topicsError,
    searchTerm = '',
    setSearchTerm,
    selectedRequestId,
    selectedTopic,
    documentName,
    archivedQuestions = [],
    isLoadingQuestions,
    questionsError,
    isEditMode,
    editableQuestions = [],
    isSaving,
    saveError,
    saveSuccess,
    assignmentNotice,
    assignmentError,
    isDeleting,
    deleteError,
    deleteSuccess,
    handleBackToList,
    handleTopicSelect,
    handleStartEdit,
    handleArchivedQuestionChange,
    handleCancelEdit,
    handleSaveArchivedQuestions,
    handleSaveQuestion,
    handleSaveQuestionCourses,
    handleSaveCollectionCourses,
    handleAssignTopic,
    handleRenameCollection,
    handleReloadCollection,
    handleDeleteQuestions,
    handleDeleteArchiveEntry,
  } = useArchiveWorkflow(initialCourseIds, initialRequestId);
  const hasUnsavedChanges = isEditMode && JSON.stringify(editableQuestions) !== JSON.stringify(archivedQuestions);
  const { confirmBefore, dialogProps: unsavedChangesDialog } = useUnsavedChanges(hasUnsavedChanges);
  const { activeJob } = useJobContext();
  const openedCompletedJobIdRef = useRef<string | null>(null);
  const [isResultOpen, setIsResultOpen] = React.useState(false);

  const completedExtensionRequestId =
    activeJob?.jobType === 'extend_questions' && activeJob.status === 'completed'
      ? (activeJob.resultData as { request_id?: string } | null)?.request_id ?? null
      : null;

  // Beim Klick auf die JobStatusBar (oder beim Wechsel nach /archive nach Abschluss) die Sammlung öffnen.
  useEffect(() => {
    if (!completedExtensionRequestId || !activeJob) return;
    if (openedCompletedJobIdRef.current === activeJob.jobId) return;
    if (!selectedRequestId) {
      handleTopicSelect(completedExtensionRequestId);
      setIsResultOpen(true);
    }
    // Auch bei offener Sammlung merken, sonst führt „Zurück zur Liste“ wieder hierher.
    openedCompletedJobIdRef.current = activeJob.jobId;
  // eslint-disable-next-line react-hooks/exhaustive-deps -- die Handler sind bei jedem Rendern neu
  }, [completedExtensionRequestId, activeJob, selectedRequestId]);

  useEffect(() => {
    function handleOpenActiveJob(): void {
      if (!completedExtensionRequestId) return;
      confirmBefore(() => {
        handleCancelEdit();
        handleTopicSelect(completedExtensionRequestId);
        setIsResultOpen(true);
      });
    }
    window.addEventListener('open-active-job-modal', handleOpenActiveJob);
    return () => {
      window.removeEventListener('open-active-job-modal', handleOpenActiveJob);
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- die Handler sind bei jedem Rendern neu
  }, [completedExtensionRequestId, selectedRequestId, hasUnsavedChanges]);

  const activeFilterName = React.useMemo(() => {
    let base: string | null = null;
    if (filterUnassigned) base = 'Ohne LV / Allgemein';
    else if (selectedCourseIds.length > 0) {
      const names = selectedCourseIds
        .map((cid) => courses.find((c) => c.id === cid)?.name)
        .filter(Boolean);
      base = names.join(', ');
    }
    const cleanTerm = (searchTerm || '').trim();
    if (cleanTerm) {
      return base ? `${base} (Suche: "${cleanTerm}")` : `Suche: "${cleanTerm}"`;
    }
    return base;
  }, [filterUnassigned, selectedCourseIds, courses, searchTerm]);

  const filteredArchivedQuestions = React.useMemo(() => {
    const term = (searchTerm || '').trim().toLowerCase();
    if (!term) return archivedQuestions;
    if (selectedTopic && selectedTopic.toLowerCase().includes(term)) {
      return archivedQuestions;
    }
    return archivedQuestions.filter((q) => {
      const inQuestion = q.question?.toLowerCase().includes(term);
      const inAnswer = q.answer?.toLowerCase().includes(term);
      const inRationale = q.rationale?.toLowerCase().includes(term);
      const inChoices = q.choices?.some((c) => c.toLowerCase().includes(term));
      return inQuestion || inAnswer || inRationale || inChoices;
    });
  }, [archivedQuestions, searchTerm, selectedTopic]);

  // Die gespeicherte Fassung entscheidet, damit eine Frage beim Bearbeiten nicht verschwindet.
  const filteredEditableQuestions = React.useMemo(() => {
    const visibleIds = new Set(filteredArchivedQuestions.map((q) => q.id));
    return editableQuestions.filter((q) => visibleIds.has(q.id));
  }, [editableQuestions, filteredArchivedQuestions]);

  const [deleteDialogRequestId, setDeleteDialogRequestId] = React.useState<string | null>(null);

  const [renameTarget, setRenameTarget] = React.useState<{ requestId: string; title: string } | null>(null);
  const openRenameDialog = (requestId: string, title: string) => setRenameTarget({ requestId, title });

  const openDeleteDialog = (requestId: string) => {
    setDeleteDialogRequestId(requestId);
  };
  const closeDeleteDialog = () => {
    if (!isDeleting) {
      setDeleteDialogRequestId(null);
    }
  };
  const confirmDelete = async () => {
    if (!deleteDialogRequestId) return;
    await handleDeleteArchiveEntry(deleteDialogRequestId);
    setDeleteDialogRequestId(null);
  };

  return (
    <>
      {selectedRequestId ? (
        <ArchiveQuestionDetailView
          key={selectedRequestId}
          selectedRequestId={selectedRequestId}
          selectedTopic={selectedTopic}
          documentName={documentName}
          archivedQuestions={filteredArchivedQuestions}
          isLoadingQuestions={isLoadingQuestions}
          questionsError={questionsError}
          saveError={saveError}
          deleteError={deleteError}
          saveSuccess={saveSuccess}
          isEditMode={isEditMode}
          editableQuestions={filteredEditableQuestions}
          isSaving={isSaving}
          isDeleting={isDeleting}
          onBackToList={() => confirmBefore(() => {
            setIsResultOpen(false);
            handleBackToList();
          })}
          onStartEdit={handleStartEdit}
          onArchivedQuestionChange={handleArchivedQuestionChange}
          onCancelEdit={handleCancelEdit}
          onSaveArchivedQuestions={handleSaveArchivedQuestions}
          onSaveQuestion={handleSaveQuestion}
          onReloadCollection={handleReloadCollection}
          onDeleteQuestions={handleDeleteQuestions}
          onRequestDelete={openDeleteDialog}
          onRequestRename={openRenameDialog}
          isResultOpen={isResultOpen}
          onResultOpenChange={setIsResultOpen}
          activeFilterName={activeFilterName}
          courses={courses}
          assignmentNotice={assignmentNotice}
          onSaveQuestionCourses={handleSaveQuestionCourses}
          onSaveCollectionCourses={handleSaveCollectionCourses}
        />
      ) : (
        <ArchiveTopicListView
          topics={topics}
          isLoadingTopics={isLoadingTopics}
          topicsError={topicsError}
          searchTerm={searchTerm}
          setSearchTerm={setSearchTerm}
          deleteError={deleteError}
          deleteSuccess={deleteSuccess}
          isDeleting={isDeleting}
          onTopicSelect={handleTopicSelect}
          onRequestDelete={openDeleteDialog}
          onRequestRename={openRenameDialog}
          courses={courses}
          coursesError={coursesError}
          selectedCourseIds={selectedCourseIds}
          filterUnassigned={filterUnassigned}
          groupedTopics={groupedTopics}
          onSelectAll={handleSelectAll}
          onSelectUnassigned={handleSelectUnassigned}
          onToggleCourse={handleToggleCourse}
          assignmentNotice={assignmentNotice}
          assignmentError={assignmentError}
          onAssignTopic={handleAssignTopic}
        />
      )}
      <ConfirmDialog
        isOpen={Boolean(deleteDialogRequestId)}
        title="Archiv-Eintrag löschen"
        description="Dieser Archiv-Eintrag wird unwiderruflich gelöscht. Möchten Sie fortfahren?"
        confirmLabel={isDeleting ? 'Wird gelöscht…' : 'Endgültig löschen'}
        isLoading={isDeleting}
        onConfirm={confirmDelete}
        onCancel={closeDeleteDialog}
      />
      {renameTarget && (
        <RenameDialog
          currentTitle={renameTarget.title}
          hint="Neue Fragen generiert die KI weiter zum ursprünglichen Thema."
          onSave={(title) => handleRenameCollection(renameTarget.requestId, title)}
          onClose={() => setRenameTarget(null)}
        />
      )}
      <ConfirmDialog {...unsavedChangesDialog} />
    </>
  );
};
