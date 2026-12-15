"""Tests for the API endpoints, using the fake database."""

from app import main


def test_health(client):
    """The health endpoint reports that the service is running."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_get_recipe(client):
    """An existing recipe is returned in full, without the internal ID."""
    response = client.get("/recipes/1")
    assert response.status_code == 200
    body = response.json()
    assert "_id" not in body
    assert body["name"] == "simple pancakes"


def test_get_recipe_not_found(client):
    """A recipe id that does not exist returns a 404 error with a message."""
    response = client.get("/recipes/91")
    assert response.status_code == 404
    assert response.json()["detail"] == "Recipe 91 not found"


def test_get_recipe_invalid_id(client):
    """A recipe id that is invalid returns a 422 error."""
    response = client.get("/recipes/hi")
    assert response.status_code == 422


def test_recommendations_are_ranked(client):
    """Recipes are ranked by match score, with matched and missing ingredients."""
    response = client.post(
        "/recommendations", json={"ingredients": ["Eggs", "olive oil", "salt"]}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ingredients"] == ["egg", "olive oil", "salt"]
    names = [recipe["name"] for recipe in body["results"]]
    assert names == ["tomato omelette", "garlic pasta", "simple pancakes"]
    top = body["results"][0]
    assert top["matched_ingredients"] == ["egg", "olive oil", "salt"]
    assert top["missing_ingredients"] == ["tomato"]


def test_recommendations_max_minutes(client):
    """Recipes are filtered by maximum cooking time."""
    response = client.post(
        "/recommendations", json={"ingredients": ["butter"], "max_minutes": 10}
    )
    names = [recipe["name"] for recipe in response.json()["results"]]
    assert names == ["grilled cheese"]


def test_recommendations_min_rating(client):
    """Recipes are filtered by minimum rating."""
    response = client.post(
        "/recommendations", json={"ingredients": ["olive oil"], "min_rating": 4.5}
    )
    names = [recipe["name"] for recipe in response.json()["results"]]
    assert names == ["garlic pasta"]


def test_recommendations_limit(client):
    """Recipes are limited by the specified number."""
    response = client.post(
        "/recommendations", json={"ingredients": ["egg"], "limit": 1}
    )
    assert response.json()["count"] == 1


def test_recommendations_no_results(client):
    """When no recipes match the criteria, an empty list is returned."""
    response = client.post("/recommendations", json={"ingredients": ["charcoal"]})
    assert response.status_code == 200
    assert response.json()["results"] == []


def test_recommendations_empty_ingredients(client):
    """When no ingredients are provided, a 422 message is returned."""
    response = client.post("/recommendations", json={"ingredients": ["", "  "]})
    assert response.status_code == 422
    assert response.json()["detail"] == "Provide at least 1 ingredient"


def test_recommendations_invalid_rating(client):
    """When an invalid rating is provided, a 422 message is returned."""
    response = client.post(
        "/recommendations", json={"ingredients": ["egg"], "min_rating": "-1"}
    )
    assert response.status_code == 422


def test_recommendations_exclude(client):
    """Recipes containing excluded ingredients are filtered out."""
    response = client.post(
        "/recommendations", json={"ingredients": ["egg"], "exclude": ["milk"]}
    )
    names = [recipe["name"] for recipe in response.json()["results"]]
    assert names == ["tomato omelette"]


def test_shopping_list(client):
    """The shopping list endpoint returns a list of missing ingredients."""
    response = client.post(
        "/shopping-list", json={"recipe_ids": [1, 5], "have": ["Eggs"]}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["recipe_count"] == 2
    items = {item["ingredient"]: item["used_in"] for item in body["items"]}
    assert set(items) == {"bread", "butter", "cheese", "flour", "milk"}
    assert sorted(items["butter"]) == ["grilled cheese", "simple pancakes"]


def test_shopping_list_no_recipes(client):
    """When no recipe IDs are provided, 422 is returned."""
    response = client.post("/shopping-list", json={"recipe_ids": []})
    assert response.status_code == 422


def test_shopping_list_unknown_recipe(client):
    """When an unknown recipe ID is provided, 404 is returned."""
    response = client.post("/shopping-list", json={"recipe_ids": [91]})
    assert response.status_code == 404
    assert "91" in response.json()["detail"]


def test_indexes_created(fake_recipes):
    """Ensure that indexes are created for the fake recipes."""
    main.create_indexes(fake_recipes)
    names = fake_recipes.index_information()
    assert "minutes_1" in names
    assert "avg_rating_1" in names
    assert "tags_1" in names


def test_recommendations_assume_pantry(client):
    """Salt is treated as owned by default."""
    response = client.post(
        "/recommendations", json={"ingredients": ["egg", "tomato", "olive oil"]}
    )
    top = response.json()["results"][0]
    assert top["name"] == "tomato omelette"
    assert top["match_score"] == 1.0
    assert top["missing_ingredients"] == []


def test_recommendations_without_pantry(client):
    """Salt is listed as missing when pantry staples are not assumed."""
    response = client.post(
        "/recommendations",
        json={"ingredients": ["egg", "tomato", "olive oil"], "assume_pantry": False},
    )
    top = response.json()["results"][0]
    assert top["missing_ingredients"] == ["salt"]


def test_shopping_list_pantry_option(client):
    """Salt is left off the shopping list unless pantry staples are not assumed."""
    default = client.post("/shopping-list", json={"recipe_ids": [3]}).json()
    assert "salt" not in [item["ingredient"] for item in default["items"]]
    full = client.post(
        "/shopping-list", json={"recipe_ids": [3], "assume_pantry": False}
    ).json()
    assert "salt" in [item["ingredient"] for item in full["items"]]


def test_shopping_list_includes_recipe_links(client):
    """Each item in the shopping list includes links to the recipes it is used in."""
    response = client.post("/shopping-list", json={"recipe_ids": [5, 1]})
    assert response.json()["recipes"] == [
        {"recipe_id": 5, "name": "grilled cheese"},
        {"recipe_id": 1, "name": "simple pancakes"},
    ]


def test_recommendations_max_calories(client):
    """Recipes above the calorie limit are filtered out."""
    response = client.post(
        "/recommendations", json={"ingredients": ["egg"], "max_calories": 300}
    )
    names = [recipe["name"] for recipe in response.json()["results"]]
    assert names == ["tomato omelette"]


def test_recommendations_include_calories(client):
    """Each result includes its calories."""
    response = client.post("/recommendations", json={"ingredients": ["egg"]})
    calories = {r["name"]: r["calories"] for r in response.json()["results"]}
    assert calories == {"tomato omelette": 220.0, "simple pancakes": 350.0}


def test_recommendations_invalid_calories(client):
    """A calorie limit that is not positive returns 422."""
    response = client.post(
        "/recommendations", json={"ingredients": ["egg"], "max_calories": -5}
    )
    assert response.status_code == 422


def test_recommendations_tag_filter(client):
    """Recipes are filtered by tags, only ones with the tags are returned."""
    response = client.post(
        "/recommendations",
        json={"ingredients": ["egg", "olive oil", "salt"], "tags": ["Breakfast"]},
    )
    names = [recipe["name"] for recipe in response.json()["results"]]
    assert names == ["tomato omelette", "simple pancakes"]


def test_recommendations_all_tags_required(client):
    """Recipes are filtered by all specified tags, only ones with all tags are returned."""
    response = client.post(
        "/recommendations",
        json={"ingredients": ["egg"], "tags": ["breakfast", "quick"]},
    )
    names = [recipe["name"] for recipe in response.json()["results"]]
    assert names == ["tomato omelette"]


def test_most_common_tags_first(client):
    """Recipes with the most common tags are returned first."""
    response = client.get("/tags")
    assert response.status_code == 200
    top = response.json()["tags"][:3]
    assert top == [
        {"tag": "vegetarian", "count": 3},
        {"tag": "breakfast", "count": 2},
        {"tag": "quick", "count": 2},
    ]


def test_tags_limit(client):
    """The tags endpoint respects the limit parameter."""
    response = client.get("/tags", params={"limit": 2})
    assert len(response.json()["tags"]) == 2


def test_calorie_index_created(fake_recipes):
    """An index is created for the calorie filter."""
    main.create_indexes(fake_recipes)
    assert "nutrition.calories_1" in fake_recipes.index_information()


def test_search_recipes_case_insensitive(client):
    """Search is case-insensitive."""
    response = client.get("/recipes", params={"search": "TOMATO OMELETTE"})
    names = [recipe["name"] for recipe in response.json()["results"]]
    assert names == ["tomato omelette"]
    assert response.status_code == 200


def test_search_recipes_sorted_by_rating(client):
    """Search results are sorted by average rating descending, then by name."""
    response = client.get("/recipes", params={"search": "e"})
    results = [r["name"] for r in response.json()["results"]]
    assert results == ["grilled cheese", "simple pancakes", "tomato omelette"]


def test_search_recipes_special_characters(client):
    """Search handles special characters correctly."""
    response = client.get("/recipes", params={"search": "["})
    assert response.status_code == 200
    assert response.json()["results"] == []


def test_search_recipes_missing_search(client):
    """Search without providing a search term returns a 422 error."""
    response = client.get("/recipes")
    assert response.status_code == 422


def test_search_recipes_no_results(client):
    """Search with a term that matches no recipes returns an empty list."""
    response = client.get("/recipes", params={"search": "pickles"})
    assert response.status_code == 200
    assert response.json()["results"] == []


def test_search_recipes_blank_search(client):
    """Search with a blank search term returns a 422 error."""
    response = client.get("/recipes", params={"search": "    "})
    assert response.status_code == 422
    assert response.json()["detail"] == "Provide a recipe name"
