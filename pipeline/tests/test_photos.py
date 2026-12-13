from hn.photos import credit, large_url, tidy_author


def meta(**kw):
    return {k: {"value": v} for k, v in kw.items()}


def test_credit():
    c = credit(meta(LicenseShortName="CC BY-SA 4.0", Artist='<a href="x">Ann &amp; Bo</a>', LicenseUrl="http://cc/by-sa"))
    assert c == {"author": "Ann & Bo", "license": "CC BY-SA 4.0", "license_url": "https://cc/by-sa"}
    assert credit(meta(LicenseShortName="CC BY 3.0", Artist="A", Attribution="Please credit B"))["author"] == "Please credit B"
    assert credit(meta(LicenseShortName="Public domain"))["author"] == ""


def test_unusable_licenses():
    assert credit({}) is None
    assert credit(meta(LicenseShortName="GFDL", Artist="A")) is None
    assert credit(meta(LicenseShortName="CC BY 2.0")) is None  # nobody to credit


def test_tidy_author():
    assert tidy_author("Unknown authorUnknown author") == "Unknown author"
    assert tidy_author("User:Vmenkov") == "Vmenkov"
    assert tidy_author("This illustration was made by Peter Potrowl. Please credit this with") == "Peter Potrowl"
    assert tidy_author("Orin Zebest Camera location37° 42′ N") == "Orin Zebest"


def test_large_url():
    u = "https://thumb.example/a/A.jpg/500px-A.jpg?utm_source=x"
    assert large_url({"small": u, "width": 4000}) == "https://thumb.example/a/A.jpg/960px-A.jpg"
    assert large_url({"small": u, "width": 800}) == "https://thumb.example/a/A.jpg/500px-A.jpg"


def test_small_url():
    from hn.photos import small_url
    orig = "https://upload.wikimedia.org/wikipedia/commons/d/da/A.jpg?utm_source=x"
    assert small_url({"small": orig, "width": 416}) == "https://thumb.wikimedia.org/wikipedia/commons/thumb/d/da/A.jpg/330px-A.jpg"
    assert small_url({"small": orig, "width": 180}) is None
    assert small_url({"small": "https://t/thumb/a/500px-A.jpg?u", "width": 900}) == "https://t/thumb/a/500px-A.jpg"
