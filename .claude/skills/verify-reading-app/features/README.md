# Reading App feature map

Index of user-facing features and how to verify each with `scripts/drive.mjs`. Run all six journeys after any change to `frontend/src/auth/`, `frontend/src/pages/LoginPage.tsx`, `frontend/src/components/Header.tsx`, `frontend/src/lib/api.ts`, or routing in `frontend/src/App.tsx`. Also run `create-book` and `create-site` after changes to `ItemForm.tsx`, `TagInput.tsx`, `ItemDetailPage.tsx`, `frontend/src/lib/validation.ts` or `backend/app/`.

| Feature | File | Journeys | Status |
| --- | --- | --- | --- |
| Sign in / sign out | [auth.md](auth.md) | `login-failure`, `login-success`, `logout` | drivable |
| Route guarding and navigation | [navigation.md](navigation.md) | `login-guard`, `login-success` | drivable |
| Book and site list | [item-list.md](item-list.md) | none yet | blocked: list API not implemented |
| Item create and detail | [item-crud.md](item-crud.md) | `create-book`, `create-site` | drivable |
| Item edit / delete | [item-crud.md](item-crud.md) | none yet | blocked: PUT / DELETE not implemented |
