import pytest
from app.parser.terraform.terraform_parser import TerraformParser


@pytest.mark.asyncio
async def test_multi_file_provenance_and_cross_file_refs():
    files = {
        "network.tf": (
            "# Network definitions\n"
            "resource \"aws_vpc\" \"main\" {\n"
            "  cidr_block = \"10.0.0.0/16\"\n"
            "}\n\n"
            "/* Multiline\n"
            "   comment */\n"
            "resource \"aws_subnet\" \"public\" {\n"
            "  vpc_id     = aws_vpc.main.id\n"
            "  cidr_block = \"10.0.1.0/24\"\n"
            "}\n"
        ),
        "compute.tf": (
            "resource \"aws_instance\" \"web\" {\n"
            "  ami           = \"ami-123456\"\n"
            "  instance_type = \"t3.micro\"\n"
            "  subnet_id     = aws_subnet.public.id\n"
            "}\n"
        ),
    }
    parser = TerraformParser()
    result = await parser.parse(files)

    assert result.errors == []
    by_name = {r.name: r for r in result.resources}
    assert set(by_name.keys()) == {"aws_vpc.main", "aws_subnet.public", "aws_instance.web"}

    assert by_name["aws_vpc.main"].file == "network.tf"
    assert by_name["aws_vpc.main"].line == 2
    assert by_name["aws_subnet.public"].file == "network.tf"
    assert by_name["aws_subnet.public"].line == 8
    assert by_name["aws_instance.web"].file == "compute.tf"
    assert by_name["aws_instance.web"].line == 1

    rel_pairs = {(r.source, r.target) for r in result.relationships}
    assert ("aws_subnet.public", "aws_vpc.main") in rel_pairs
    assert ("aws_instance.web", "aws_subnet.public") in rel_pairs


@pytest.mark.asyncio
async def test_preserves_lists_over_10_and_strings_over_200_chars():
    ingress_blocks = "\n".join(
        f'  ingress {{\n    from_port   = {8000 + i}\n    to_port     = {8000 + i}\n    protocol    = "tcp"\n    cidr_blocks = ["10.0.{i}.0/24"]\n  }}'
        for i in range(12)
    )
    long_desc = "A" * 250 + "_TAIL_MARKER"
    tf = (
        f'resource "aws_security_group" "many" {{\n'
        f'  name        = "many-rules"\n'
        f'  description = "{long_desc}"\n'
        f"{ingress_blocks}\n"
        f"}}\n"
    )
    parser = TerraformParser()
    result = await parser.parse({"sg.tf": tf})
    assert result.errors == []
    sg = result.resources[0]
    assert len(sg.properties["ingress"]) == 12
    assert sg.properties["ingress"][11]["from_port"] == 8011
    assert sg.properties["description"].endswith("_TAIL_MARKER")
    assert len(sg.properties["description"]) == 262


@pytest.mark.asyncio
async def test_duplicate_resource_and_invalid_hcl_diagnostics():
    files = {
        "a.tf": 'resource "aws_vpc" "dup" {\n  cidr_block = "10.0.0.0/16"\n}\n',
        "b.tf": 'resource "aws_vpc" "dup" {\n  cidr_block = "10.1.0.0/16"\n}\n',
        "broken.tf": 'resource "aws_vpc" "bad" { cidr_block = ',
    }
    parser = TerraformParser()
    result = await parser.parse(files)
    assert any("broken.tf" in err for err in result.errors)
    assert any("Duplicate resource identity 'aws_vpc.dup'" in w for w in result.warnings)
