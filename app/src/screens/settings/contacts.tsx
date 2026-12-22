import { Screen } from '@/components/screen';
import { ContactsEditor } from '@/screens/settings/contact-editor';

export default function Contacts() {
  return (
    <Screen contentContainerStyle={{ flexGrow: 1 }}>
      <ContactsEditor />
    </Screen>
  );
}
