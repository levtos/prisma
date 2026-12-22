import { Row, Rows } from '@/components/ui/blocks';
import { changeLines, type ChangeLine, type FieldChange, type NameOf } from './changeLines';

export { changedFields, type FieldChange } from './changeLines';

export function ChangeRows({ lines }: { lines: ChangeLine[] }) {
  return lines.length ? <Rows role="list" className="ux-rows-plain">{lines.map((line, index) => <div role="listitem" key={index}><Row title={line.label} sub={line.text} /></div>)}</Rows> : null;
}
export const FieldChanges = ({ changes, name }: { changes: FieldChange[]; name?: NameOf }) => <ChangeRows lines={changeLines(changes, name)} />;
