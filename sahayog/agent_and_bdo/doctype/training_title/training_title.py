# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class TrainingTitle(Document):
    """Master list of training titles offered in the L&D calendar."""

    def before_save(self):
        if self.training_title:
            self.training_title = self.training_title.strip()
        if not self.get("category"):
            self.category = "Other"
        aliases = self.get("aliases") or ""
        cleaned_aliases = []
        seen_aliases = set()
        for alias in str(aliases).splitlines():
            alias = alias.strip()
            if not alias:
                continue
            key = alias.lower()
            if key in seen_aliases:
                continue
            seen_aliases.add(key)
            cleaned_aliases.append(alias)
        self.aliases = "\n".join(cleaned_aliases)
