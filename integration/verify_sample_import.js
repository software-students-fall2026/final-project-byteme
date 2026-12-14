// Executed by mongosh against the disposable integration_recipes database.
// Print a stable snapshot only after all data and index checks pass.
function check(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

const recipes = db.getCollection("recipes");
const documents = recipes.find({}, { _id: 0 }).sort({ recipe_id: 1 }).toArray();

check(documents.length === 30, "Expected exactly thirty bundled sample recipes");
check(
  JSON.stringify(documents.map((recipe) => recipe.recipe_id)) ===
    JSON.stringify(Array.from({ length: 30 }, (_, index) => index + 1)),
  "Missing or duplicate sample recipe IDs"
);

for (const recipe of documents) {
  check(
    typeof recipe.name === "string" && recipe.name.trim().length > 0,
    `Recipe ${recipe.recipe_id} has no name`
  );
  check(
    Number.isFinite(recipe.minutes) && recipe.minutes > 0,
    `Recipe ${recipe.recipe_id} has invalid cooking time`
  );
  check(
    Number.isFinite(recipe.avg_rating) && recipe.avg_rating > 0 && recipe.avg_rating <= 5,
    `Recipe ${recipe.recipe_id} has no usable average rating`
  );
  check(
    Number.isInteger(recipe.rating_count) && recipe.rating_count >= 1,
    `Recipe ${recipe.recipe_id} has no rating count`
  );
  check(
    Array.isArray(recipe.ingredients_normalized) &&
      recipe.ingredients_normalized.length > 0 &&
      recipe.ingredients_normalized.every((item) => typeof item === "string" && item.trim()),
    `Recipe ${recipe.recipe_id} has invalid normalized ingredients`
  );
  check(
    Array.isArray(recipe.steps) && recipe.steps.length > 0,
    `Recipe ${recipe.recipe_id} has no cooking steps`
  );
  check(
    recipe.nutrition && Number.isFinite(recipe.nutrition.calories) && recipe.nutrition.calories > 0,
    `Recipe ${recipe.recipe_id} has no usable calorie value`
  );
}

check(
  documents[0].ingredients_normalized.includes("egg") &&
    !documents[0].ingredients_normalized.includes("eggs"),
  "Sample eggs should be normalized to egg"
);

const indexes = recipes.getIndexes();
check(
  indexes.some((index) => index.key.recipe_id === 1 && index.unique === true),
  "The importer must create a unique recipe_id index"
);
check(
  indexes.some((index) => index.key.ingredients_normalized === 1),
  "The importer must create an ingredient lookup index"
);

print(JSON.stringify(documents));
