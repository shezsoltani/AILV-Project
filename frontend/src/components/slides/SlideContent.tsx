import { IndentDecrease, IndentIncrease, Plus, X } from 'lucide-react';
import logo from '../../assets/fh_logo.png';
import type { SlideColumn, SlideDraft } from '../../types/slides';
import { getPointText, isSubPoint, toPoint } from '../../utils/subPoint';
import { FormattedText } from '../shared/FormattedText';

interface EditableTextProps {
  value: string;
  label: string;
  onChange?: (value: string) => void;
  onRemove?: () => void;
  removeLabel?: string;
  isIndented?: boolean;
  onToggleIndent?: () => void;
}

function EditableText({
  value, label, onChange, onRemove, removeLabel, isIndented, onToggleIndent,
}: EditableTextProps) {
  const indentLabel = isIndented ? 'Zum Hauptpunkt machen' : 'Zum Unterpunkt machen';

  if (!onChange) {
    return <span><FormattedText text={value} /></span>;
  }

  return (
    <div className="slides-preview__bullet-edit-group">
      <textarea
        className="slides-preview__input slides-preview__input--bullet"
        aria-label={label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        rows={2}
      />
      {onToggleIndent && (
        <button type="button" className="icon-button" onClick={onToggleIndent} title={indentLabel} aria-label={indentLabel}>
          {isIndented ? <IndentDecrease aria-hidden="true" /> : <IndentIncrease aria-hidden="true" />}
        </button>
      )}
      {onRemove && (
        <button
          type="button"
          className="icon-button icon-button--danger"
          onClick={onRemove}
          title={removeLabel}
          aria-label={removeLabel}
        >
          <X aria-hidden="true" />
        </button>
      )}
    </div>
  );
}

interface AddButtonProps {
  label: string;
  onClick: () => void;
}

function AddButton({ label, onClick }: AddButtonProps) {
  return (
    <button type="button" className="slides-preview__add-btn" onClick={onClick}>
      <Plus size={18} aria-hidden="true" />
      {label}
    </button>
  );
}

const replaceAt = (values: string[], index: number, value: string): string[] =>
  values.map((current, i) => (i === index ? value : current));

const removeAt = (values: string[], index: number): string[] => values.filter((_, i) => i !== index);

// Nummern und Buchstaben zählen nur Hauptpunkte, wie in PowerPoint.
const getMarker = (layout: SlideDraft['layout'], bullets: string[], index: number): string => {
  const mainPointsBefore = bullets.slice(0, index).filter((bullet) => !isSubPoint(bullet)).length;
  if (isSubPoint(bullets[index])) return '•';
  if (layout === 'objectives') return '✓';
  if (layout === 'agenda') return `${mainPointsBefore + 1}`;
  if (layout === 'process') return `${mainPointsBefore + 1}.`;
  if (layout === 'question') return String.fromCharCode('A'.charCodeAt(0) + mainPointsBefore);
  return '•';
};

interface ComparisonProps {
  columns: SlideColumn[];
  onChange?: (columns: SlideColumn[]) => void;
}

function Comparison({ columns, onChange }: ComparisonProps) {
  const rowCount = Math.max(0, ...columns.map((column) => column.points.length));
  const rows = Array.from({ length: rowCount }, (_, row) => row);

  // Spalten können verschieden lang sein; beim Bearbeiten bekommen alle gleich viele Zeilen.
  const changePoints = (update: (points: string[], column: number) => string[]) =>
    onChange?.(columns.map((column, index) => ({
      ...column,
      points: update(rows.map((row) => column.points[row] ?? ''), index),
    })));

  return (
    <>
      <table className="slides-preview__comparison">
        <thead>
          <tr>
            {columns.map((column, index) => (
              <th key={index} scope="col">
                <EditableText
                  value={column.heading}
                  label={`Überschrift Spalte ${index + 1}`}
                  onChange={onChange && ((heading) =>
                    onChange(columns.map((current, i) => (i === index ? { ...current, heading } : current))))}
                />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row}>
              {columns.map((column, index) => (
                <td key={index}>
                  <EditableText
                    value={column.points[row] ?? ''}
                    label={`Spalte ${index + 1}, Zeile ${row + 1}`}
                    onChange={onChange && ((value) =>
                      changePoints((points, i) => (i === index ? replaceAt(points, row, value) : points)))}
                    onRemove={index === columns.length - 1
                      ? () => changePoints((points) => removeAt(points, row))
                      : undefined}
                    removeLabel="Zeile löschen"
                  />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {onChange && (
        <AddButton label="Zeile hinzufügen" onClick={() => changePoints((points) => [...points, 'Neuer Punkt'])} />
      )}
    </>
  );
}

interface SlideContentProps {
  slide: SlideDraft;
  // Mit onChange lassen sich alle Texte direkt auf der Folie bearbeiten.
  onChange?: (slide: SlideDraft) => void;
}

export function SlideContent({ slide, onChange }: SlideContentProps) {
  const { layout, bullets } = slide;
  const examples = slide.examples ?? [];
  const change = onChange && ((fields: Partial<SlideDraft>) => onChange({ ...slide, ...fields }));

  const hasText = typeof slide.body_text === 'string';
  const isFreetext = !layout && hasText;
  const isCode = layout === 'code';
  const textLabel = isCode ? 'Code' : isFreetext ? 'Freitext' : 'Text';
  const canAddBullets = slide.slide_type !== 'title';
  const hasRows = layout === 'objectives' || layout === 'agenda' || layout === 'question';
  const canIndent = canAddBullets && !hasRows;
  const hasBullets = layout !== 'comparison' && layout !== 'section' && layout !== 'discussion' && !isFreetext;
  const BulletList = layout === 'process' || layout === 'agenda' || layout === 'question' ? 'ol' : 'ul';

  return (
    <div className="slides-preview__content">
      {change ? (
        <textarea
          className="slides-preview__title slides-preview__input slides-preview__input--title"
          aria-label="Folientitel"
          value={slide.title}
          onChange={(event) => change({ title: event.target.value })}
          rows={2}
        />
      ) : (
        <h2 className="slides-preview__title"><span><FormattedText text={slide.title} /></span></h2>
      )}

      {layout === 'section' && <img className="slides-preview__section-logo" src={logo} alt="" />}

      {hasText && (
        change ? (
          <textarea
            className={`slides-preview__input slides-preview__input--body${isCode ? ' slides-preview__input--code' : ''}`}
            aria-label={textLabel}
            spellCheck={!isCode}
            value={slide.body_text ?? ''}
            onChange={(event) => change({ body_text: event.target.value })}
            rows={isFreetext || layout === 'discussion' ? 8 : layout === 'example' ? 5 : 3}
          />
        ) : isCode ? (
          <pre className="slides-preview__code"><code>{slide.body_text}</code></pre>
        ) : (
          <p className={`slides-preview__body-text${layout ? ` slides-preview__body-text--${layout}` : ''}`}><FormattedText text={slide.body_text ?? ''} /></p>
        )
      )}

      {layout === 'comparison' && (
        <Comparison columns={slide.columns ?? []} onChange={change && ((columns) => change({ columns }))} />
      )}

      {hasBullets && (bullets.length > 0 || change) && (
        <BulletList
          className={`slides-preview__bullets${hasRows ? ' slides-preview__bullets--rows' : ''}${layout ? ` slides-preview__bullets--${layout}` : ''}`}
        >
          {bullets.map((bullet, index) => (
            <li className={`slides-preview__bullet${isSubPoint(bullet) ? ' slides-preview__bullet--sub' : ''}`} key={index}>
              <span className="slides-preview__bullet-marker" aria-hidden="true">{getMarker(layout, bullets, index)}</span>
              <EditableText
                value={getPointText(bullet)}
                label={`Punkt ${index + 1}`}
                onChange={change && ((value) =>
                  change({ bullets: replaceAt(bullets, index, toPoint(value, isSubPoint(bullet))) }))}
                isIndented={isSubPoint(bullet)}
                onToggleIndent={change && canIndent && (index > 0 || isSubPoint(bullet))
                  ? () => change({ bullets: replaceAt(bullets, index, toPoint(getPointText(bullet), !isSubPoint(bullet))) })
                  : undefined}
                onRemove={change && (() => change({ bullets: removeAt(bullets, index) }))}
                removeLabel="Punkt löschen"
              />
            </li>
          ))}
          {change && canAddBullets && (
            <li className="slides-preview__bullet slides-preview__bullet--add">
              <AddButton label="Punkt hinzufügen" onClick={() => change({ bullets: [...bullets, 'Neuer Punkt'] })} />
            </li>
          )}
        </BulletList>
      )}

      {examples.length > 0 && (
        <ul className="slides-preview__examples" aria-label="Beispiele">
          {examples.map((example, index) => (
            <li className="slides-preview__example" key={index}>
              <span className="slides-preview__example-label" aria-hidden="true">Bsp.</span>
              <EditableText
                value={example}
                label={`Beispiel ${index + 1}`}
                onChange={change && ((value) => change({ examples: replaceAt(examples, index, value) }))}
                onRemove={change && (() => change({ examples: removeAt(examples, index) }))}
                removeLabel="Beispiel löschen"
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
