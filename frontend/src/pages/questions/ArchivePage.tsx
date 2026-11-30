// src/pages/ArchivePage.tsx
// Orchestrator: schaltet zwischen Themen-Liste und Detail-Ansicht und steuert den Lösch-Dialog.

import React, { useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ConfirmDialog } from '../../components/shared';
import { useJobContext } from '../../context/JobContext';
import { readArchiveCourseIds } from '../../utils/archiveCourseUrl';
import { useArchiveWorkflow } from '../../hooks/questions/useArchiveWorkflow';
import { ArchiveTopicListView } from './ArchiveTopicListView';
import { ArchiveQuestionDetailView } from './ArchiveQuestionDetailView';

export const ArchivePage: React.FC = () => {
  // Von der LV-Verwaltung aus kann das Archiv mit vorgewählter LV geöffnet werden.
  const [searchParams] = useSearchParams();
  const [initialCourseIds] = React.useState(() => readArchiveCourseIds(searchParams));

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
    archivedQuestions = [],
    isLoadingQuestions,
    questionsError,
    isEditMode,
    editableQuestions = [],
    isSaving,
    saveError,
    saveSuccess,
    assignmentNotice,
    isDeleting,
    deleteError,
    deleteSuccess,
    handleBackToList,
    handleTopicSelect,
    handleStartEdit,
    handleArchivedQuestionChange,
    handleCancelEdit,
    handleSaveArchivedQuestions,
    handleSaveQuestionCourses,
    handleReloadCollection,
    handleDeleteArchiveEntry,
  } = useArchiveWorkflow(initialCourseIds);
  const { activeJob } = useJobContext();
  const openedCompletedJobIdRef = useRef<string | null>(null);

  const completedExtensionRequestId =
    activeJob?.jobType === 'extend_questions' && activeJob.status === 'completed'
      ? (activeJob.resultData as { request_id?: string } | null)?.request_id ?? null
      : null;

  // Beim Klick auf die JobStatusBar (oder beim Wechsel nach /archive nach Abschluss) die Sammlung öffnen.
  useEffect(() => {
    if (!completedExtensionRequestId || !activeJob) return;
    if (!selectedRequestId && openedCompletedJobIdRef.current !== activeJob.jobId) {
      openedCompletedJobIdRef.current = activeJob.jobId;
      handleTopicSelect(completedExtensionRequestId);
    }
  }, [completedExtensionRequestId, activeJob, selectedRequestId]);

  useEffect(() => {
    function handleOpenActiveJob(): void {
      if (completedExtensionRequestId) {
        handleTopicSelect(completedExtensionRequestId);
      }
    }
    window.addEventListener('open-active-job-modal', handleOpenActiveJob);
    return () => {
      window.removeEventListener('open-active-job-modal', handleOpenActiveJob);
    };
  }, [completedExtensionRequestId]);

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

  const filteredEditableQuestions = React.useMemo(() => {
    const term = (searchTerm || '').trim().toLowerCase();
    if (!term) return editableQuestions;
    if (selectedTopic && selectedTopic.toLowerCase().includes(term)) {
      return editableQuestions;
    }
    return editableQuestions.filter((q) => {
      const inQuestion = q.question?.toLowerCase().includes(term);
      const inAnswer = q.answer?.toLowerCase().includes(term);
      const inRationale = q.rationale?.toLowerCase().includes(term);
      const inChoices = q.choices?.some((c) => c.toLowerCase().includes(term));
      return inQuestion || inAnswer || inRationale || inChoices;
    });
  }, [editableQuestions, searchTerm, selectedTopic]);

  const [deleteDialogRequestId, setDeleteDialogRequestId] = React.useState<string | null>(null);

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
          selectedRequestId={selectedRequestId}
          selectedTopic={selectedTopic}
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
          onBackToList={handleBackToList}
          onStartEdit={handleStartEdit}
          onArchivedQuestionChange={handleArchivedQuestionChange}
          onCancelEdit={handleCancelEdit}
          onSaveArchivedQuestions={handleSaveArchivedQuestions}
          onReloadCollection={handleReloadCollection}
          onRequestDelete={openDeleteDialog}
          activeFilterName={activeFilterName}
          courses={courses}
          assignmentNotice={assignmentNotice}
          onSaveQuestionCourses={handleSaveQuestionCourses}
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
          courses={courses}
          coursesError={coursesError}
          selectedCourseIds={selectedCourseIds}
          filterUnassigned={filterUnassigned}
          groupedTopics={groupedTopics}
          onSelectAll={handleSelectAll}
          onSelectUnassigned={handleSelectUnassigned}
          onToggleCourse={handleToggleCourse}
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
    </>
  );
};
